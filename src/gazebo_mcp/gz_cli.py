"""What the gz command line needs and what its output means.

gz exits 0 on timeouts, rejected requests and unknown message types, so the
exit code alone never proves success (checked against gz 10.1.0).
"""

import re
import subprocess
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree

_BAD_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_FUEL_MODEL = re.compile(
    r"https?://fuel\.(?:gazebosim|ignitionrobotics)\.org/(?:1\.0/)?"
    r"([^/?#]+)/models/([^/?#]+)(?:/(\d+|tip)(?=/|$))?"
)


def is_safe_name(name: str) -> bool:
    """True if name can be used as a file name that stays in its directory."""
    return (
        bool(name)
        and len(name) <= 120
        and not _BAD_NAME_CHARS.search(name)
        and not name.startswith(".")
        and name == name.strip()
    )


def fuel_model_url(uri: str) -> str | None:
    """The URL Gazebo knows a Fuel model by, or None if uri is not one."""
    found = _FUEL_MODEL.match(uri)
    if not found:
        return None
    owner, name, version = found.groups()
    url = f"https://fuel.gazebosim.org/1.0/{_quoted(owner)}/models/{_quoted(name)}"
    return f"{url}/{version}" if version and version != "tip" else url


def _quoted(part: str) -> str:
    return quote(unquote(part), safe="")


def text_format_string(value: str) -> str:
    """Quote value as a protobuf text-format string."""
    escaped = value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")
    return f"'{escaped}'"


def message_body(payload: str) -> str:
    """Drop braces around a whole message: gz rejects them at the top level."""
    payload = payload.strip()
    if payload.startswith("{") and payload.endswith("}"):
        return payload[1:-1].strip()
    return payload


def timed_out(result: subprocess.CompletedProcess) -> bool:
    return "timed out" in f"{result.stdout}{result.stderr}"


def service_error(result: subprocess.CompletedProcess, rep_type: str) -> str | None:
    """Why a `gz service` request failed, or None if it succeeded."""
    out, err = result.stdout.strip(), result.stderr.strip()
    if result.returncode != 0 or timed_out(result) or (err and not out):
        return err or out or f"gz service exited with code {result.returncode}"
    if rep_type.endswith(".Boolean") and "data: true" not in out:
        return "The service answered false: the simulation refused the request."
    return None


def sdf_world_name(path: Path) -> tuple[str | None, str]:
    """(name, "") of the first <world> in an SDF file, or (None, reason)."""
    try:
        root = ElementTree.parse(path).getroot()
    except OSError as e:
        return None, f"cannot read {path}: {e}"
    except ElementTree.ParseError as e:
        return None, f"not valid XML: {e}"
    world = root.find("world")
    if world is None:
        return None, "the file has no <world>; spawn models with spawn_model instead"
    return world.get("name") or "default", ""


def log_errors(log_path: Path, limit: int = 5) -> list[str]:
    """The last error lines a sim wrote to its log."""
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [line for line in text.splitlines() if "[error]" in line.lower()][-limit:]
