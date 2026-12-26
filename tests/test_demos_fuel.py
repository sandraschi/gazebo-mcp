"""Demo and Fuel routes, with Gazebo and the network replaced."""

import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web_sota" / "backend"))

from routes import demos, fuel

import gazebo_mcp.server as srv
from gazebo_mcp.gz_cli import fuel_model_url, sdf_world_name

FUEL = "https://fuel.gazebosim.org/1.0"
WORLD = b'<sdf version="1.9"><world name="inner"/></sdf>'


@pytest.fixture(autouse=True)
def depot(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "WORLD_DIR", tmp_path / "worlds")
    monkeypatch.setattr(srv, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(srv, "DEPOT_FILE", tmp_path / "worlds" / "registry.json")
    monkeypatch.setattr(fuel, "WORLD_DIR", tmp_path / "worlds")
    monkeypatch.setattr(fuel, "_FUEL_CACHE", None)
    monkeypatch.setattr(fuel, "_FUEL_TAGS", None)
    srv.WORLD_DIR.mkdir()
    (srv.JOBS_DIR / "j1").mkdir(parents=True)


# --- demos ---------------------------------------------------------------


@pytest.fixture
def gazebo(monkeypatch):
    """Records spawns and stops of a sim whose inner world name is 'inner'."""
    calls: dict = {"spawned": {}, "stopped": [], "spawn_ok": True}

    def start(world, *_):
        assert world in srv._load_depot()
        return {"success": True, "job_id": "j1", "gz_world": "inner"}

    def spawn(path, name, world):
        assert world == "inner", "must spawn into the world start_sim reported"
        calls["spawned"][name] = ElementTree.parse(path).getroot().find("model")
        return {"success": calls["spawn_ok"], "error": "refused"}

    monkeypatch.setattr(srv, "start_sim", start)
    monkeypatch.setattr(srv, "spawn_model", spawn)
    monkeypatch.setattr(srv, "stop_sim", lambda j: calls["stopped"].append(j) or {})
    monkeypatch.setattr(srv, "sim_status", lambda: {"gz_version": "10.1.0"})
    return calls


async def test_demo_runs_on_a_fresh_install(gazebo):
    r = await demos.run_demo(demos.RunDemoBody(demo_id="slalom_course"))
    assert r["success"], r
    assert sdf_world_name(srv.WORLD_DIR / "empty_world.sdf")[0] == "empty_world"
    assert r["cmd_vel_topic"] == f"/model/{r['rover']}/cmd_vel"
    cones = [m for n, m in gazebo["spawned"].items() if n.startswith("cone")]
    assert len({m.findtext("pose") for m in cones}) == 5, "cones share a position"
    assert set(srv._load_depot()) == {"empty_world"}, "demo models are not worlds"


async def test_demo_keeps_an_unregistered_world_file(gazebo):
    mine = srv.WORLD_DIR / "empty_world.sdf"
    mine.write_bytes(WORLD)
    r = await demos.run_demo(demos.RunDemoBody(demo_id="rover_quickstart"))
    assert r["success"], r
    assert mine.read_bytes() == WORLD


async def test_failed_demo_reports_and_stops_its_sim(gazebo):
    gazebo["spawn_ok"] = False
    r = await demos.run_demo(demos.RunDemoBody(demo_id="rover_quickstart"))
    assert r["success"] is False
    assert "refused" in r["message"]
    assert gazebo["stopped"] == ["j1"]


def test_rover_uses_the_topic_we_report(monkeypatch):
    monkeypatch.setattr(srv, "sim_status", lambda: {"gz_version": "10.1.0"})
    model = ElementTree.fromstring(
        demos._rover_sdf("r", 0.6, 0.4, 0.2, 0.09, "1 0 0 1")
    )
    assert model.findtext("model/plugin/topic") == "/model/r/cmd_vel"


# --- Fuel worlds ---------------------------------------------------------


@pytest.fixture
def fuel_site(monkeypatch):
    pages: dict = {}

    def get(url, **_):
        body = pages.get(url)
        request = httpx.Request("GET", url)
        if body is None:
            return httpx.Response(404, request=request)
        if isinstance(body, bytes):
            return httpx.Response(200, content=body, request=request)
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr(httpx, "get", get)
    return pages


async def test_fuel_lists_worlds(fuel_site):
    fuel_site[f"{FUEL}/worlds?page=1&per_page=100"] = [
        {"owner": "Open Robotics", "name": "Tug & Co", "tags": ["Car"]}
    ]
    r = await fuel.list_fuel(tag="car")
    assert r["worlds"][0]["name"] == "Open Robotics/Tug & Co"
    assert r["worlds"][0]["depot_name"] == "Open_Robotics_Tug_Co"


async def test_fuel_world_download(fuel_site):
    files = f"{FUEL}/Open%20Robotics/worlds/Tug%20%26%20Co/tip/files"
    fuel_site[files] = {
        "file_tree": [
            {"name": "thumbnails", "children": [{"name": "x.sdf"}]},
            {"name": "a_model.sdf"},
            {"name": "main.world"},
        ]
    }
    fuel_site[f"{files}/a_model.sdf"] = b'<sdf version="1.9"><model name="m"/></sdf>'
    fuel_site[f"{files}/main.world"] = WORLD
    r = await fuel.load_from_fuel({"name": "Open Robotics/Tug & Co"})
    assert r["success"], r
    assert Path(srv._load_depot()["Open_Robotics_Tug_Co"]["path"]).read_bytes() == WORLD


async def test_failed_fuel_download_keeps_the_old_world(fuel_site):
    old = srv.WORLD_DIR / "a_b.sdf"
    old.write_bytes(WORLD)
    fuel_site[f"{FUEL}/a/worlds/b/tip/files"] = {"file_tree": [{"name": "m.sdf"}]}
    fuel_site[f"{FUEL}/a/worlds/b/tip/files/m.sdf"] = b"<sdf/>"
    r = await fuel.load_from_fuel({"name": "a/b"})
    assert r["success"] is False
    assert "world" in r["error"]
    assert old.read_bytes() == WORLD
    assert list(srv.WORLD_DIR.iterdir()) == [old]
    assert (await fuel.load_from_fuel({"name": "a/gone"}))["success"] is False


# --- Fuel models ---------------------------------------------------------


@pytest.mark.parametrize(
    ("uri", "expected"),
    [
        (f"{FUEL}/O/models/M/tip/files/model.sdf", f"{FUEL}/O/models/M"),
        (f"{FUEL}/O/models/A B/3/model.sdf", f"{FUEL}/O/models/A%20B/3"),
        (f"{FUEL}/O/models/A%20B", f"{FUEL}/O/models/A%20B"),
        (f"{FUEL}/O/worlds/W/tip/files/w.sdf", None),
        ("https://example.com/fuel.gazebosim.org/1.0/O/models/M", None),
        ("C:/models/box.sdf", None),
    ],
)
def test_fuel_model_url(uri, expected):
    assert fuel_model_url(uri) == expected


def test_fuel_models_are_fetched_whole(monkeypatch):
    """model.sdf alone spawns "successfully" without its meshes."""
    ran = []

    def run(args, timeout):
        ran.append(args)
        out, err = ("", "") if args[0] == "fuel" else ("data: true", "")
        if "Missing" in str(args):
            err = "Download failed because Fetch failed.\n REST response code: 404"
        return subprocess.CompletedProcess(args, 0, out, err)

    monkeypatch.setattr(srv, "_find_gz", lambda: ["gz"])
    monkeypatch.setattr(srv, "_run_gz", run)
    r = srv.spawn_model(f"{FUEL}/O/models/M/tip/files/model.sdf", "m", "inner")
    assert r["success"], r
    assert ran[0] == ["fuel", "download", "-u", f"{FUEL}/O/models/M"]
    spawned = (srv.WORLD_DIR / "spawned_m.sdf").read_text()
    assert f"<include><uri>{FUEL}/O/models/M</uri></include>" in spawned

    ran.clear()
    r = srv.spawn_model(f"{FUEL}/O/models/Missing", "x", "inner")
    assert r["success"] is False
    assert "404" in r["error"]
    assert len(ran) == 1, "must not spawn what was not downloaded"
