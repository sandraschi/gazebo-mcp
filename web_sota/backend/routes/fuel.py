"""Gazebo Fuel world browser - list, search, and download worlds."""

import asyncio
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import httpx
from fastapi import APIRouter

from gazebo_mcp.gz_cli import is_safe_name, sdf_world_name
from gazebo_mcp.server import WORLD_DIR, _load_depot, _save_depot

router = APIRouter(tags=["Fuel"])

_FUEL_API = "https://fuel.gazebosim.org/1.0"
_PAGE_SIZE = 100
_FUEL_CACHE: list[dict] | None = None
_FUEL_TAGS: list[str] | None = None


def _depot_name(owner: str, world: str) -> str:
    return re.sub(r"[^A-Za-z0-9.-]+", "_", f"{owner}_{world}").strip("_.")


async def _get(url: str) -> httpx.Response:
    resp = await asyncio.to_thread(httpx.get, url, follow_redirects=True, timeout=60)
    resp.raise_for_status()
    return resp


@router.get("/api/fuel")
async def list_fuel(search: str = "", tag: str = ""):
    """List available worlds from Gazebo Fuel, optionally filtered by search text or tag."""
    global _FUEL_CACHE
    if _FUEL_CACHE is None:
        all_worlds = []
        page = 1
        while True:
            resp = await _get(f"{_FUEL_API}/worlds?page={page}&per_page={_PAGE_SIZE}")
            data = resp.json()
            for w in data:
                all_worlds.append(
                    {
                        "name": f"{w['owner']}/{w['name']}",
                        "depot_name": _depot_name(w["owner"], w["name"]),
                        "tags": w.get("tags") or [],
                        "description": (w.get("description") or "")[:120],
                        "downloads": w.get("downloads", 0),
                        "license": w.get("license_name", ""),
                    }
                )
            if len(data) < _PAGE_SIZE:
                break
            page += 1
        _FUEL_CACHE = all_worlds
    results = _FUEL_CACHE
    if search:
        q = search.lower()
        results = [
            w
            for w in results
            if q in w["name"].lower() or q in w["description"].lower()
        ]
    if tag:
        results = [w for w in results if tag in [t.lower() for t in w["tags"]]]
    return {"worlds": results, "count": len(results), "total": len(_FUEL_CACHE)}


@router.get("/api/fuel/tags")
async def list_fuel_tags():
    """List all unique tags across Fuel worlds for category filtering."""
    global _FUEL_TAGS
    if _FUEL_TAGS is None:
        if _FUEL_CACHE is None:
            await list_fuel()
        seen = set()
        for w in _FUEL_CACHE or []:
            for t in w["tags"]:
                seen.add(t.lower())
        _FUEL_TAGS = sorted(seen)
    return {"tags": _FUEL_TAGS, "count": len(_FUEL_TAGS)}


@router.post("/api/fuel/load")
async def load_from_fuel(body: dict):
    """Download a world from Gazebo Fuel by its 'owner/world' name."""
    owner, _, world = body.get("name", "").partition("/")
    if not (is_safe_name(owner) and is_safe_name(world)):
        return {"success": False, "error": "Invalid name: use 'owner/world'"}
    name = _depot_name(owner, world)
    dest = WORLD_DIR / f"{name}.sdf"
    part = WORLD_DIR / f"{name}.part"
    files = (
        f"{_FUEL_API}/{quote(owner, safe='')}/worlds/{quote(world, safe='')}/tip/files"
    )
    try:
        # The file name differs per world, and some also hold model files.
        tree = (await _get(files)).json()["file_tree"]
        for entry in tree:
            if not entry["name"].endswith((".sdf", ".world")):
                continue
            url = f"{files}/{quote(entry['name'], safe='')}"
            part.write_bytes((await _get(url)).content)
            if sdf_world_name(part)[0] is None:
                continue
            part.replace(dest)
            depot = _load_depot()
            depot[name] = {"uri": url, "path": str(dest.resolve())}
            _save_depot(depot)
            return {"success": True, "name": name, "path": str(dest)}
        return {"success": False, "error": "This Fuel entry has no usable world file"}
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        part.unlink(missing_ok=True)
