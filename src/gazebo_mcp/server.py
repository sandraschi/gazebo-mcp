import asyncio
import atexit
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import httpx
from fastmcp import Context, FastMCP
from platformdirs import user_data_dir

from gazebo_mcp.gz_cli import (
    fuel_model_url,
    is_safe_name,
    log_errors,
    message_body,
    sdf_world_name,
    service_error,
    text_format_string,
    timed_out,
)

mcp = FastMCP("gazebo-mcp")

# The packaged backend has no console: without this every gz call opens a terminal window.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_READ_ONLY = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_MUTATING = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": False,
}
_DESTRUCTIVE = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": False,
}
_OLLAMA_MODEL = os.environ.get("GAZEBO_MCP_OLLAMA_MODEL", "llama3.2:3b")


# Returns the directory that should hold worlds/ and jobs/.
# Running from the repo keeps the data inside the repository;
# When installed fall back to the per-user application data dir.
# GAZEBO_MCP_DATA_DIR overrides everything.
def _data_root() -> Path:
    override = os.environ.get("GAZEBO_MCP_DATA_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        return path.resolve()
    repo_location = Path(__file__).resolve().parent.parent.parent
    if (repo_location / "pyproject.toml").is_file():
        return repo_location
    return Path(user_data_dir("gazebo-mcp", appauthor=False)).resolve()


DATA_ROOT = _data_root()
WORLD_DIR = DATA_ROOT / "worlds"
JOBS_DIR = DATA_ROOT / "jobs"
DEPOT_FILE = WORLD_DIR / ".depot" / "registry.json"

WORLD_DIR.mkdir(parents=True, exist_ok=True)
JOBS_DIR.mkdir(parents=True, exist_ok=True)
DEPOT_FILE.parent.mkdir(parents=True, exist_ok=True)

_jobs: dict = {}

# Seconds start_sim waits for the world to come up.
START_TIMEOUT = 20.0

_BAD_NAME = {
    "success": False,
    "error": "Invalid name: use a plain file name without path separators or any of "
    '< > : " | ? *, not starting with a dot.',
}


def _find_job_dir(job_id: str) -> Path | None:
    """The job's directory, or None if there is no such job."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
        return None
    job_dir = JOBS_DIR / job_id
    return job_dir if job_dir.is_dir() else None


def _is_running(job: dict) -> bool:
    proc = job.get("process")
    return proc is not None and proc.poll() is None


def _load_depot() -> dict:
    if DEPOT_FILE.exists():
        return json.loads(DEPOT_FILE.read_text())
    return {}


def _save_depot(depot: dict):
    DEPOT_FILE.write_text(json.dumps(depot, indent=2))


GZ_MODE: str | None = None  # cached by _find_gz(): "native" | "wsl" | None


def _to_wsl_path(p) -> str:
    """Translate a Windows path to its /mnt/<drive>/ WSL equivalent."""
    pp = Path(p).resolve()
    if not pp.drive:
        return str(pp).replace("\\", "/")
    drive = pp.drive.rstrip(":").lower()
    rest = str(pp)[len(pp.drive) :].replace("\\", "/")
    return f"/mnt/{drive}{rest}"


def _find_gz() -> list[str] | None:
    """Return the gz command prefix: ['<gz>'] natively, or ['wsl', '-e', 'gz'] via WSL2.

    Native Windows Gazebo support is effectively nonexistent; on Windows hosts
    the supported path is Gazebo installed inside the default WSL2 distro.
    GUI mode (headless=False) renders through WSLg. Sets module-level GZ_MODE.
    """
    global GZ_MODE
    for candidate in ["gz", "ign"]:
        which = shutil.which(candidate)
        if which:
            GZ_MODE = "native"
            return [which]
    if shutil.which("wsl"):
        try:
            r = subprocess.run(
                ["wsl", "-e", "bash", "-lc", "command -v gz"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=20,
                creationflags=_NO_WINDOW,
            )
            if r.returncode == 0 and r.stdout.strip():
                GZ_MODE = "wsl"
                return ["wsl", "-e", "gz"]
        except Exception:
            pass
    GZ_MODE = None
    return None


def _gz_path(p) -> str:
    """A filesystem path as the gz process will see it (WSL-translated when applicable)."""
    return _to_wsl_path(p) if GZ_MODE == "wsl" else str(p)


def _run_gz(args: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Run one gz command to completion."""
    return subprocess.run(
        [*(_find_gz() or ["gz"]), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=_NO_WINDOW,
    )


def _request(
    service: str, req_type: str, rep_type: str, request: str, timeout_ms: int
) -> subprocess.CompletedProcess:
    args = ["service", "-s", service, "--reqtype", req_type, "--reptype", rep_type]
    args += ["--timeout", str(timeout_ms), "--req", message_body(request)]
    return _run_gz(args, timeout_ms / 1000 + 15)


def _publish_twist(topic: str, command: str) -> str | None:
    """Publish a gz.msgs.Twist; returns the reason if it reached nobody."""
    info = _run_gz(["topic", "-i", "-t", topic], 15)
    if "No subscribers" in info.stdout + info.stderr:
        return f"Nothing in the simulation listens on topic '{topic}'. See topic_list."
    result = _run_gz(
        ["topic", "-t", topic, "-m", "gz.msgs.Twist", "-p", message_body(command)], 15
    )
    if result.returncode != 0 or result.stderr.strip():
        return result.stderr.strip() or f"gz topic exited with {result.returncode}"
    return None


def _detect_gz_version() -> str | None:
    gz = _find_gz()
    if not gz:
        return None
    try:
        result = subprocess.run(
            [*gz, "sim", "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=_NO_WINDOW,
        )
        return result.stdout.strip() or result.stderr.strip() or "unknown"
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Sim tools (1-13)
# ---------------------------------------------------------------------------


@mcp.tool(annotations=_READ_ONLY)
def sim_status() -> dict:
    """Health check: Gazebo CLI availability, world dirs, active jobs.

    ## Return Format
    {"gz_available": bool, "gz_version": str|None, "world_dir_exists": bool, "worlds_in_depot": int, "active_jobs": int}

    ## Examples
    sim_status()
    """
    gz = _find_gz()
    return {
        "gz_available": gz is not None,
        "gz_mode": GZ_MODE,
        "gz_path": gz,
        "gz_version": _detect_gz_version(),
        "world_dir_exists": WORLD_DIR.exists(),
        "worlds_in_depot": len(_load_depot()),
        "active_jobs": sum(1 for j in _jobs.values() if _is_running(j)),
        "jobs_dir_exists": JOBS_DIR.exists(),
    }


@mcp.tool(annotations=_MUTATING)
def load_world(uri: str, name: str) -> dict:
    """Load an SDF world file into the simulation depot.

    uri: local file path or URL (will download via httpx)
    name: friendly name for the depot

    ## Return Format
    {"success": bool, "name": str, "path": str}

    ## Examples
    load_world(uri="https://raw.githubusercontent.com/gazebosim/gz-sim/main/examples/worlds/empty.sdf", name="empty_world")
    load_world(uri="C:/worlds/my_world.sdf", name="my_world")
    """
    if not is_safe_name(name):
        return dict(_BAD_NAME)
    depot = _load_depot()
    dest = WORLD_DIR / f"{name}.sdf"

    if uri.startswith(("http://", "https://", "ftp://")):
        resp = httpx.get(uri, follow_redirects=True, timeout=60)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    else:
        src = Path(uri)
        if not src.exists():
            return {"success": False, "error": f"File not found: {uri}"}
        shutil.copy2(src, dest)

    depot[name] = {"uri": uri, "path": str(dest.resolve())}
    _save_depot(depot)

    return {"success": True, "name": name, "path": str(dest)}


@mcp.tool(annotations=_MUTATING)
def spawn_model(uri: str, name: str, world: str = "default") -> dict:
    """Spawn a model into a running simulation via gz service.

    uri: path or URL to SDF/URDF model file; a Gazebo Fuel model comes with its meshes
    name: model name in the simulation
    world: world name inside Gazebo, returned by start_sim as gz_world

    The world must load the UserCommands system, which handles spawning.
    confirmed is False if this Gazebo version only acknowledges the request.

    ## Return Format
    {"success": bool, "name": str, "world": str, "confirmed": bool}
    {"success": False, "error": str}

    ## Examples
    spawn_model(uri="C:/models/box.sdf", name="box", world="empty_world")
    """
    if not _find_gz():
        return {"success": False, "error": "Gazebo (gz sim) not found on PATH"}
    if not is_safe_name(name):
        return dict(_BAD_NAME)

    if fuel_url := fuel_model_url(uri):
        # model.sdf alone would spawn without its meshes. Gazebo fetches the
        # whole model into its own cache, and the include finds it there.
        try:
            result = _run_gz(["fuel", "download", "-u", fuel_url], 180)
        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"Download timed out: {fuel_url}"}
        output = f"{result.stdout}\n{result.stderr}".strip()
        if result.returncode != 0 or "failed" in output.lower():
            return {"success": False, "error": f"Failed to download model: {output}"}
        model_path = WORLD_DIR / f"spawned_{name}.sdf"
        model_path.write_text(
            '<?xml version="1.0"?>\n<sdf version="1.9">'
            f"<include><uri>{fuel_url}</uri></include></sdf>\n",
            encoding="utf-8",
        )
    elif uri.startswith(("http://", "https://")):
        model_path = WORLD_DIR / f"spawned_{name}.sdf"
        try:
            resp = httpx.get(uri, follow_redirects=True, timeout=30)
            resp.raise_for_status()
            model_path.write_bytes(resp.content)
        except Exception as e:
            return {"success": False, "error": f"Failed to download model: {e}"}
    else:
        model_path = Path(uri)
        if not model_path.is_file():
            return {"success": False, "error": f"Model file not found: {uri}"}

    request = (
        f"sdf_filename: {text_format_string(_gz_path(model_path))}, "
        f"name: {text_format_string(name)}"
    )
    types = ("gz.msgs.EntityFactory", "gz.msgs.Boolean")
    service = f"/world/{world}/create"
    confirmed = True
    try:
        # The blocking variant answers with the outcome; plain create says true
        # to anything it queues. Older Gazebo versions only have the latter.
        result = _request(f"{service}/blocking", *types, request, 5000)
        if timed_out(result):
            confirmed = False
            result = _request(service, *types, request, 5000)
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Spawn timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}

    if timed_out(result):
        running = sorted({j["gz_world"] for j in _jobs.values() if _is_running(j)})
        return {
            "success": False,
            "error": f"World '{world}' does not answer spawn requests. It is not "
            "running, or it does not load the UserCommands system. "
            f"Worlds started here: {running or 'none'}.",
        }
    error = service_error(result, types[1])
    if error:
        return {"success": False, "name": name, "world": world, "error": error}
    return {"success": True, "name": name, "world": world, "confirmed": confirmed}


def _world_is_up(gz_world: str) -> bool:
    return f"/world/{gz_world}/stats" in _run_gz(["topic", "-l"], 15).stdout.split()


def _terminate(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def _stop_all_sims() -> list[str]:
    """Stop every sim of this process: nothing can stop them once it is gone."""
    stopped = []
    for job_id, job in list(_jobs.items()):
        if _is_running(job):
            _terminate(job["process"])
            stopped.append(job_id)
    return stopped


atexit.register(_stop_all_sims)


@mcp.tool(annotations=_MUTATING)
def start_sim(
    world_name: str, headless: bool = True, extra_args: str = "", paused: bool = False
) -> dict:
    """Start a Gazebo simulation in a background process and wait until it is up.

    world_name: name from load_world / list_worlds
    headless: if True, runs without GUI (-s flag)
    extra_args: additional CLI flags for gz sim
    paused: if True, physics waits until the world is unpaused

    Returns job_id for use with get_state, stop_sim, apply_control, and gz_world,
    the world's name inside Gazebo, for use with spawn_model and service_call.
    ready is False if the sim is still loading. A clean server exit stops the sim.

    ## Return Format
    {"success": bool, "job_id": str, "world_name": str, "gz_world": str, "headless": bool, "ready": bool, "pid": int}
    {"success": False, "error": str}

    ## Examples
    start_sim(world_name="empty_world", headless=True)
    start_sim(world_name="my_world", headless=False)
    """
    depot = _load_depot()
    if world_name not in depot:
        return {"success": False, "error": f"World '{world_name}' not found in depot"}

    gz = _find_gz()
    if not gz:
        return {"success": False, "error": "Gazebo (gz sim) not found on PATH"}

    gz_world, reason = sdf_world_name(Path(depot[world_name]["path"]))
    if gz_world is None:
        return {"success": False, "error": f"'{world_name}' cannot be run: {reason}"}
    try:
        if _world_is_up(gz_world):
            return {
                "success": False,
                "error": f"A simulation of world '{gz_world}' is already running. "
                "Stop it first (see list_jobs).",
            }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Gazebo does not respond (gz topic -l)"}

    job_id = uuid.uuid4().hex[:8]

    cmd = [*gz, "sim", _gz_path(depot[world_name]["path"])]
    if headless:
        cmd.append("-s")
    if not paused:
        cmd.append("-r")
    if extra_args:
        cmd.extend(a for a in extra_args.split() if a not in cmd)

    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    # Log to file, never PIPE: undrained pipes deadlock chatty sims.
    log_path = job_dir / "runner.log"
    try:
        with open(log_path, "w", encoding="utf-8") as log_fh:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                creationflags=_NO_WINDOW,
            )
    except FileNotFoundError:
        return {"success": False, "error": f"Gazebo binary not found: {gz}"}

    _jobs[job_id] = {
        "process": proc,
        "world_name": world_name,
        "gz_world": gz_world,
        "headless": headless,
        "started_at": time.time(),
        "log_path": str(log_path),
    }

    meta = {
        "world_name": world_name,
        "headless": headless,
        "cmd": " ".join(cmd),
        "gz_mode": GZ_MODE,
    }
    (job_dir / "metadata.json").write_text(json.dumps(meta, indent=2))

    ready = False
    deadline = time.monotonic() + START_TIMEOUT
    while proc.poll() is None and not ready and time.monotonic() < deadline:
        time.sleep(0.5)
        try:
            ready = _world_is_up(gz_world)
        except subprocess.TimeoutExpired:
            pass

    # gz stays alive after failing to load a world, so a live process that
    # logged errors and never offered the world has failed too.
    errors = log_errors(log_path)
    if proc.poll() is not None or (errors and not ready):
        if proc.poll() is None:
            _terminate(proc)
        return {
            "success": False,
            "job_id": job_id,
            "error": "The simulation did not start: "
            + ("; ".join(errors) or f"gz exited with code {proc.returncode}"),
        }

    return {
        "success": True,
        "job_id": job_id,
        "world_name": world_name,
        "gz_world": gz_world,
        "headless": headless,
        "ready": ready,
        "pid": proc.pid,
    }


@mcp.tool(annotations=_MUTATING)
def stop_sim(job_id: str) -> dict:
    """Stop a running Gazebo simulation by job_id.

    Only sims started by this server process can be stopped.

    ## Return Format
    {"success": bool, "job_id": str, "stopped": bool, "error": str (on failure)}

    ## Examples
    stop_sim(job_id="abc12345")
    """
    job_dir = _find_job_dir(job_id)
    if job_dir is None:
        return {"success": False, "error": f"Job '{job_id}' not found"}

    if job_id not in _jobs:
        return {
            "success": False,
            "job_id": job_id,
            "stopped": False,
            "error": f"Job '{job_id}' belongs to an earlier server process, so this "
            "one cannot stop it. If topic_list still shows its world, end that "
            "gz process by hand.",
        }

    if _is_running(_jobs[job_id]):
        _terminate(_jobs[job_id]["process"])
    _jobs[job_id]["process"] = None
    (job_dir / "stop.signal").touch()

    return {"success": True, "job_id": job_id, "stopped": True}


@mcp.tool(annotations=_READ_ONLY)
def get_state(job_id: str) -> dict:
    """Get current simulation state from job metadata and process status.

    ## Return Format
    {"success": bool, "job_id": str, "running": bool, "pid": int|None, "started_at": float|None, "log_errors": list}

    ## Examples
    get_state(job_id="abc12345")
    """
    job_dir = _find_job_dir(job_id)
    if job_dir is None:
        return {"success": False, "error": f"No state data for job '{job_id}'"}

    meta_path = job_dir / "metadata.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    job_info = _jobs.get(job_id)
    proc = job_info.get("process") if job_info else None
    running = proc is not None and proc.poll() is None
    return_code = proc.poll() if proc and not running else None

    stderr_snippet = ""
    log_path = job_dir / "runner.log"
    if not running and log_path.exists():
        try:
            stderr_snippet = log_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass

    return {
        "success": True,
        "job_id": job_id,
        "running": running,
        "return_code": return_code,
        "pid": proc.pid if proc else None,
        "world_name": meta.get("world_name"),
        "headless": meta.get("headless"),
        "started_at": job_info.get("started_at") if job_info else None,
        "stderr_snippet": stderr_snippet[-500:] if stderr_snippet else "",
        "log_errors": log_errors(log_path),
    }


@mcp.tool(annotations=_MUTATING)
def apply_control(job_id: str, topic: str = "", command: str = "") -> dict:
    """Publish a velocity command (gz.msgs.Twist) to a Gazebo topic.

    Fails if nothing in the simulation listens on the topic.

    job_id: target simulation job
    topic: Gazebo topic name (e.g. /model/vehicle/cmd_vel)
    command: Twist in protobuf text format

    ## Return Format
    {"success": bool, "job_id": str, "topic": str, "error": str (on failure)}

    ## Examples
    apply_control(job_id="abc12345", topic="/model/vehicle/cmd_vel", command="linear: {x: 0.5}")
    """
    if not _find_gz():
        return {"success": False, "error": "Gazebo (gz sim) not found on PATH"}

    job_dir = _find_job_dir(job_id)
    if job_dir is None:
        return {"success": False, "error": f"Job '{job_id}' not found"}

    if topic:
        try:
            error = _publish_twist(topic, command)
        except Exception as e:
            error = str(e)
        if error:
            return {"success": False, "job_id": job_id, "topic": topic, "error": error}

        ctrl_entry = {"topic": topic, "command": command, "applied_at": time.time()}
        ctrl_file = job_dir / "control.json"
        existing = json.loads(ctrl_file.read_text()) if ctrl_file.exists() else []
        existing.append(ctrl_entry)
        ctrl_file.write_text(json.dumps(existing, indent=2))

        return {"success": True, "job_id": job_id, "topic": topic}

    return {"success": False, "error": "No topic specified"}


@mcp.tool(annotations=_READ_ONLY)
def topic_list() -> dict:
    """List all active Gazebo topics in the running simulation.

    Rescued from the retired ag-gazebo-bridge fork (its only peer-free
    CLI tools with no gazebo-mcp equivalent).

    ## Return Format
    {"success": bool, "topics": list, "count": int}

    ## Examples
    topic_list()
    """
    gz = _find_gz()
    if not gz:
        return {"success": False, "error": "Gazebo (gz sim) not found on PATH"}
    try:
        result = subprocess.run(
            [*gz, "topic", "-l"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Topic list timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}
    if result.returncode != 0:
        return {
            "success": False,
            "error": result.stderr.strip() or "gz topic -l failed",
        }
    topics = [t.strip() for t in result.stdout.splitlines() if t.strip()]
    return {"success": True, "topics": topics, "count": len(topics)}


@mcp.tool(annotations=_MUTATING)
def service_call(
    service: str, req_type: str, rep_type: str, request: str, timeout: int = 1000
) -> dict:
    """Call an arbitrary Gazebo service (spawn, delete, pause, custom).

    Rescued from the retired ag-gazebo-bridge fork. spawn_model covers the
    common EntityFactory case; this is the escape hatch for everything else.

    service: service name (e.g. /world/default/create)
    req_type: request message type (e.g. gz.msgs.EntityFactory)
    rep_type: response message type (e.g. gz.msgs.Boolean)
    request: request payload in protobuf text format
    timeout: wait for reply, ms

    ## Return Format
    {"success": bool, "service": str, "output": str, "error": str (on failure)}

    ## Examples
    service_call(service="/world/default/control", req_type="gz.msgs.WorldControl", rep_type="gz.msgs.Boolean", request="pause: true")
    """
    if not _find_gz():
        return {"success": False, "error": "Gazebo (gz sim) not found on PATH"}
    try:
        result = _request(service, req_type, rep_type, request, timeout)
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Service call timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}
    output = result.stdout.strip()
    error = service_error(result, rep_type)
    if error:
        return {"success": False, "service": service, "output": output, "error": error}
    return {"success": True, "service": service, "output": output}


@mcp.tool(annotations=_READ_ONLY)
def list_worlds() -> dict:
    """List all loaded worlds in the depot with metadata.

    ## Return Format
    {"success": bool, "worlds": dict, "count": int}

    ## Examples
    list_worlds()
    """
    depot = _load_depot()
    return {"success": True, "worlds": depot, "count": len(depot)}


@mcp.tool(annotations=_READ_ONLY)
def list_jobs() -> dict:
    """List active and completed simulation jobs.

    ## Return Format
    {"success": bool, "active": list, "completed": list, "total": int}

    ## Examples
    list_jobs()
    """
    active = []
    completed = []

    for jid, info in _jobs.items():
        proc = info.get("process")
        if proc and proc.poll() is None:
            active.append(
                {"job_id": jid, "world_name": info["world_name"], "running": True}
            )
        else:
            completed.append(
                {"job_id": jid, "world_name": info["world_name"], "running": False}
            )

    for job_dir in sorted(JOBS_DIR.iterdir()):
        if not job_dir.is_dir() or job_dir.name in _jobs:
            continue
        meta_path = job_dir / "metadata.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            completed.append(
                {
                    "job_id": job_dir.name,
                    "world_name": meta.get("world_name", "unknown"),
                    "stop_requested": (job_dir / "stop.signal").exists(),
                }
            )

    return {
        "success": True,
        "active": active,
        "completed": completed,
        "total": len(active) + len(completed),
    }


@mcp.tool(annotations=_DESTRUCTIVE)
def delete_world(name: str) -> dict:
    """Delete a world from the depot (registry entry + SDF file).

    Refuses while a live sim job is running on that world — stop it first.

    name: depot world name

    ## Return Format
    {"success": bool, "name": str}

    ## Examples
    delete_world(name="old_world")
    """
    depot = _load_depot()
    if name not in depot:
        return {"success": False, "error": f"World '{name}' not in depot"}
    running = [
        jid
        for jid, info in _jobs.items()
        if info.get("world_name") == name
        and info.get("process") is not None
        and info["process"].poll() is None
    ]
    if running:
        return {
            "success": False,
            "error": f"World '{name}' is in use by running job(s): {running}. Stop them first.",
        }
    entry = depot.pop(name)
    _save_depot(depot)
    try:
        p = Path(entry.get("path", ""))
        if p.is_file() and WORLD_DIR in p.resolve().parents:
            p.unlink()
    except Exception:
        pass
    return {"success": True, "name": name}


@mcp.tool(annotations=_MUTATING)
def rename_world(old_name: str, new_name: str) -> dict:
    """Rename a depot world (registry key + SDF file on disk).

    old_name: current depot name
    new_name: desired depot name (letters, digits, _)

    ## Return Format
    {"success": bool, "old_name": str, "new_name": str}

    ## Examples
    rename_world(old_name="empty_world", new_name="empty_baseline")
    """
    import re as _re

    depot = _load_depot()
    if old_name not in depot:
        return {"success": False, "error": f"World '{old_name}' not in depot"}
    clean = _re.sub(r"[^A-Za-z0-9_]+", "_", new_name).strip("_")
    if not clean:
        return {"success": False, "error": "New name is empty after sanitizing"}
    if clean in depot:
        return {"success": False, "error": f"World '{clean}' already exists"}
    entry = depot.pop(old_name)
    try:
        p = Path(entry.get("path", ""))
        if p.is_file() and WORLD_DIR in p.resolve().parents:
            target = p.with_name(f"{clean}.sdf")
            p.rename(target)
            entry["path"] = str(target)
    except Exception as e:
        depot[old_name] = entry
        _save_depot(depot)
        return {"success": False, "error": f"Rename failed: {e}"}
    depot[clean] = entry
    _save_depot(depot)
    return {"success": True, "old_name": old_name, "new_name": clean}


# ---------------------------------------------------------------------------
# AI workflow helpers
# ---------------------------------------------------------------------------


async def _ask_ollama(prompt: str, timeout: float) -> str:
    """Generate with the local fallback model; raises if it cannot answer."""
    resp = await asyncio.to_thread(
        httpx.post,
        "http://127.0.0.1:11434/api/generate",
        json={"model": _OLLAMA_MODEL, "prompt": prompt, "stream": False},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()["response"]


def _extract_json(text: str) -> dict | None:
    for m in re.finditer(r"\{", text):
        try:
            return json.JSONDecoder().raw_decode(text, m.start())[0]
        except json.JSONDecodeError:
            continue
    return None


def _extract_json_array(text: str) -> list:
    for m in re.finditer(r"\[.*?\]", text, re.DOTALL):
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            continue
    return []


# ---------------------------------------------------------------------------
# AI workflow tools (10-14)
# ---------------------------------------------------------------------------


@mcp.tool(annotations=_MUTATING)
async def agentic_sim_workflow(goal: str, ctx: Context | None = None) -> dict:
    """Plan a multi-step simulation workflow using the host LLM. Runs nothing.

    The LLM writes a sequence of tool calls (start_sim, get_state, apply_control,
    etc.) for the described goal; the caller has to make those calls. Falls back
    to Ollama when ctx.sample is unavailable.

    ## Return Format
    {"success": bool, "executed": False, "message": str, "plan": str, "sampling_used": bool}

    ## Examples
    agentic_sim_workflow(goal="Load the empty world and start a simulation")
    agentic_sim_workflow(goal="Start a sim, apply a control command, then check the state")
    """
    tools_desc = """
Available tools (invoke with JSON):
- sim_status() - health check
- load_world(uri, name) - download SDF world
- spawn_model(uri, name, world) - spawn model into running sim
- start_sim(world_name, headless) - launch gz sim, returns job_id
- stop_sim(job_id) - stop sim
- get_state(job_id) - read process state
- apply_control(job_id, topic, command) - publish to Gazebo topic
- list_worlds() - show depot worlds
- list_jobs() - show active/completed jobs
- natural_language_control(prompt, job_id, ctx) - NL to topic command
- analyze_sim_state(job_id, ctx) - describe sim state
- analyze_sim_logs(job_id, ctx) - diagnose sim issues
- discover_model(description, ctx) - find SDF/URDF models
"""
    prompt = f"""You are a robotics simulation engineer. Your goal: {goal}

{tools_desc}

You cannot run tools here. Write the plan: the tool calls in order, with their
arguments and the reason for each. Do not claim that anything has happened."""

    planned = {
        "success": True,
        "executed": False,
        "message": "Plan only: no tool was run. Make the calls in the plan yourself.",
    }
    try:
        assert ctx is not None  # None falls through to the Ollama fallback below
        result = await ctx.sample(prompt)
        text = getattr(result, "text", None) or str(result)
        return {**planned, "plan": text.strip(), "sampling_used": True}
    except Exception as e:
        try:
            return {
                **planned,
                "plan": await _ask_ollama(prompt, 120),
                "sampling_used": False,
                "model": "ollama",
            }
        except Exception as ollama_e:
            return {
                "success": False,
                "message": f"Both sampling and Ollama fallback failed: {e}; {ollama_e}",
            }


@mcp.tool(annotations=_MUTATING)
async def natural_language_control(
    prompt: str, job_id: str, ctx: Context | None = None
) -> dict:
    """Convert a natural language command to a Gazebo topic command for a running sim.

    Reads the job's metadata.json for world info, then asks the LLM to produce
    a topic and command payload that fulfill the user's intent.

    ## Return Format
    {"success": bool, "message": str, "topic": str, "command": str, "source": str}

    ## Examples
    natural_language_control(prompt="move the robot forward", job_id="abc12345")
    natural_language_control(prompt="stop all motion", job_id="abc12345")
    """
    job_dir = _find_job_dir(job_id)
    if job_dir is None:
        return {"success": False, "message": f"Job '{job_id}' not found"}
    meta_path = job_dir / "metadata.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    nl_prompt = f"""You are a robot control engineer. The simulation has:
{json.dumps(meta, indent=2)}

The user says: "{prompt}"

Respond with ONLY a JSON object with "topic" (the Gazebo topic name) and
"command" (the payload to publish).
Example: {{"topic": "/model/vehicle/cmd_vel", "command": "linear: {{x: 0.5}}"}}"""

    sampling_used = False
    try:
        assert ctx is not None  # None falls through to the Ollama fallback below
        result = await ctx.sample(nl_prompt)
        text = getattr(result, "text", None) or str(result)
        sampling_used = True
    except Exception:
        try:
            text = await _ask_ollama(nl_prompt, 30)
        except Exception as e:
            return {"success": False, "message": f"LLM unavailable: {e}"}

    ctrl = _extract_json(text)
    if not ctrl or "topic" not in ctrl:
        return {
            "success": False,
            "message": "Could not parse LLM output as topic/command.",
            "raw_llm_output": text,
        }

    topic, command = str(ctrl["topic"]), str(ctrl.get("command", ""))
    sent = await asyncio.to_thread(apply_control, job_id, topic, command)
    return {
        "success": sent["success"],
        "message": f"Published to {topic}."
        if sent["success"]
        else f"Command not delivered: {sent['error']}",
        "topic": topic,
        "command": command,
        "source": "sampling" if sampling_used else "ollama",
    }


@mcp.tool(annotations=_READ_ONLY)
async def analyze_sim_state(job_id: str, ctx: Context | None = None) -> dict:
    """Read the current sim state and produce a natural-language analysis.

    Analyzes process state, stderr, and metadata to describe what the
    simulation is doing.

    ## Return Format
    {"success": bool, "message": str, "analysis": str, "sampling_used": bool}

    ## Examples
    analyze_sim_state(job_id="abc12345")
    """
    job_dir = _find_job_dir(job_id)
    if job_dir is None:
        return {"success": False, "message": f"Job '{job_id}' not found"}
    meta_path = job_dir / "metadata.json"
    state_path = job_dir / "control.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    controls = json.loads(state_path.read_text()) if state_path.exists() else []

    job_info = _jobs.get(job_id)
    proc = job_info.get("process") if job_info else None
    running = proc is not None and proc.poll() is None

    stderr_text = ""
    if proc:
        lp = JOBS_DIR / job_id / "runner.log"
        if lp.exists():
            try:
                stderr_text = lp.read_text(encoding="utf-8", errors="replace")
            except Exception:
                pass

    state_summary = {
        "running": running,
        "world_name": meta.get("world_name", "unknown"),
        "headless": meta.get("headless", True),
        "pid": proc.pid if proc else None,
        "recent_controls": controls[-5:] if controls else [],
        "stderr": stderr_text[-500:] if stderr_text else "",
    }

    analyze_prompt = f"""You are a robotics analyst. Given this Gazebo simulation state, describe what is happening.

State:
{json.dumps(state_summary, indent=2)}

Describe in plain English:
1. Is the simulation running stably?
2. Any errors or anomalies in the output?
3. What controls have been applied?
4. Recommendations for next steps."""

    try:
        assert ctx is not None  # None falls through to the Ollama fallback below
        result = await ctx.sample(analyze_prompt)
        text = getattr(result, "text", None) or str(result)
        return {
            "success": True,
            "message": "State analyzed.",
            "analysis": text.strip(),
            "sampling_used": True,
        }
    except Exception:
        try:
            return {
                "success": True,
                "message": "State analyzed (Ollama).",
                "analysis": await _ask_ollama(analyze_prompt, 30),
                "sampling_used": False,
            }
        except Exception as e:
            return {"success": False, "message": f"LLM unavailable: {e}"}


@mcp.tool(annotations=_READ_ONLY)
async def analyze_sim_logs(job_id: str, ctx: Context | None = None) -> dict:
    """Read the sim stderr log and ask the LLM for root-cause analysis.

    Checks for error output and process status. Useful after a sim crash
    or unexpected behaviour.

    ## Return Format
    {"success": bool, "message": str, "analysis": str, "sampling_used": bool}

    ## Examples
    analyze_sim_logs(job_id="abc12345")
    """
    job_dir = _find_job_dir(job_id)
    if job_dir is None:
        return {"success": False, "message": f"Job '{job_id}' not found"}

    stderr_text = ""
    log_path = job_dir / "runner.log"
    if log_path.exists():
        try:
            stderr_text = log_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass

    if not stderr_text:
        stop_requested = (job_dir / "stop.signal").exists()
        return {
            "success": True,
            "message": "No errors in log output.",
            "analysis": f"Job {job_id}: {'stop was requested' if stop_requested else 'still running or unknown'}. No error logs found.",
        }

    log_prompt = f"""You are a robotics debug engineer. Given these Gazebo simulation logs, diagnose any issues.

Job id: {job_id}

{stderr_text[-3000:]}

Provide:
1. What went wrong (or is everything OK)?
2. Root cause hypotheses
3. Specific suggestions to fix or improve"""

    try:
        assert ctx is not None  # None falls through to the Ollama fallback below
        result = await ctx.sample(log_prompt)
        text = getattr(result, "text", None) or str(result)
        return {
            "success": True,
            "message": "Logs analyzed.",
            "analysis": text.strip(),
            "sampling_used": True,
        }
    except Exception:
        try:
            return {
                "success": True,
                "message": "Logs analyzed (Ollama).",
                "analysis": await _ask_ollama(log_prompt, 30),
                "sampling_used": False,
            }
        except Exception as e:
            return {"success": False, "message": f"LLM unavailable: {e}"}


@mcp.tool(annotations=_MUTATING)
async def discover_model(description: str, ctx: Context | None = None) -> dict:
    """Search for and suggest Gazebo SDF/URDF model URLs from a natural-language description.

    The LLM generates candidate GitHub raw URLs or Gazebo Fuel URLs based on
    known open-source robot repos.

    ## Return Format
    {"success": bool, "message": str, "models_suggested": list, "urls_tried": list}

    ## Examples
    discover_model(description="ros2 robot arm URDF for Gazebo")
    discover_model(description="ground vehicle SDF model")
    """
    prompt = f"""Given this description: "{description}"

Suggest up to 4 URLs that might contain a Gazebo SDF or URDF robot model matching this description.
Focus on https://fuel.gazebosim.org and GitHub raw URLs from known open-source robot repos.
Return ONLY a JSON array of URLs, nothing else.
Example: ["https://fuel.gazebosim.org/1.0/OpenRobotics/models/Ambulance/tip/files/model.sdf"]"""

    try:
        assert ctx is not None  # None falls through to the Ollama fallback below
        result = await ctx.sample(prompt)
        urls = _extract_json_array(getattr(result, "text", None) or str(result))
    except Exception:
        try:
            urls = _extract_json_array(await _ask_ollama(prompt, 30))
        except Exception:
            return {"success": False, "message": "LLM unavailable for model discovery."}

    if not urls:
        return {
            "success": False,
            "message": "Could not generate model URLs from description.",
        }

    found = []
    for url in urls[:4]:
        try:
            resp = await asyncio.to_thread(
                httpx.head, url, follow_redirects=True, timeout=15
            )
            found.append({"url": url, "reachable": resp.status_code < 400})
        except Exception:
            found.append({"url": url, "reachable": False})

    return {
        "success": True,
        "message": f"Checked {len(urls)} URLs.",
        "models_suggested": [f for f in found if f["reachable"]],
        "urls_tried": urls,
    }


@mcp.tool(annotations=_DESTRUCTIVE)
def gazebo_shutdown(confirmed: bool = False) -> dict:
    """Shut down the gazebo-mcp server: stop active sims, then terminate.

    ## Return Format
    {"success": bool, "stopped_jobs": [str], "message": str}

    ## Examples
    gazebo_shutdown(confirmed=True)
    """
    if not confirmed:
        return {
            "success": False,
            "message": "Refusing: pass confirmed=true to stop active sims and terminate the server.",
        }
    stopped = _stop_all_sims()
    import os as _os
    import signal as _signal

    _os.kill(_os.getpid(), _signal.SIGTERM)
    return {
        "success": True,
        "stopped_jobs": stopped,
        "message": "gazebo-mcp server terminating.",
    }


def main():
    mcp.run()


if __name__ == "__main__":
    main()
