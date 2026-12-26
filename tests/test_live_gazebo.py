"""The sim tools against a real Gazebo. Skipped where none is installed (CI)."""

import os
import re
import sys
import time
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web_sota" / "backend"))

from routes import demos, fuel

import gazebo_mcp.server as srv

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(srv._find_gz() is None, reason="Gazebo is not installed"),
]

WORLD = """<?xml version="1.0"?>
<sdf version="1.9"><world name="mcp_live_test">
  <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
  <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
  <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
  <gravity>0 0 0</gravity>
</world></sdf>"""

MODEL = """<?xml version="1.0"?>
<sdf version="1.9"><model name="slider">
  <link name="body"><inertial><mass>1</mass></inertial></link>
  <plugin filename="gz-sim-velocity-control-system" name="gz::sim::systems::VelocityControl"/>
</model></sdf>"""

TOPIC = "/model/mcp_live_slider/cmd_vel"


@pytest.fixture(scope="module", autouse=True)
def partition():
    """Keep these sims apart from any other: `gz model` asks the first it finds."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("GZ_PARTITION", f"mcp_live_{os.getpid()}")
        mp.setenv("WSLENV", f"GZ_PARTITION:{os.environ.get('WSLENV', '')}")
        yield


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    root = tmp_path_factory.mktemp("live")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(srv, "WORLD_DIR", root / "worlds")
        mp.setattr(srv, "JOBS_DIR", root / "jobs")
        mp.setattr(srv, "DEPOT_FILE", root / "worlds" / "registry.json")
        srv.WORLD_DIR.mkdir()
        srv.JOBS_DIR.mkdir()
        (root / "world.sdf").write_text(WORLD)
        (root / "slider.sdf").write_text(MODEL)
        srv.load_world(str(root / "world.sdf"), "live")
        started = srv.start_sim("live")
        assert started["success"], started
        try:
            yield {**started, "root": root}
        finally:
            srv.stop_sim(started["job_id"])


def slider_x() -> float:
    out = srv._run_gz(["model", "-m", "mcp_live_slider", "-p"], 15).stdout
    found = re.search(r"\[(-?[\d.]+) -?[\d.]+ -?[\d.]+\]", out)
    assert found, out
    return float(found.group(1))


def test_core_loop(sim):
    """Start, spawn, drive, pause, stop: the reason this server exists."""
    assert sim["ready"] is True

    spawned = srv.spawn_model(
        str(sim["root"] / "slider.sdf"), "mcp_live_slider", sim["gz_world"]
    )
    assert spawned["success"], spawned
    again = srv.spawn_model(str(sim["root"] / "world.sdf"), "bad", sim["gz_world"])
    assert again["success"] is False, "a world file is not a model"

    driven = srv.apply_control(sim["job_id"], TOPIC, "linear: {x: 1.0}")
    assert driven["success"], driven
    time.sleep(1.5)
    assert slider_x() > 0.5, "sim is paused or the command never arrived"

    paused = srv.service_call(
        f"/world/{sim['gz_world']}/control",
        "gz.msgs.WorldControl",
        "gz.msgs.Boolean",
        "{pause: true}",
        3000,
    )
    assert paused["success"], paused
    x = slider_x()
    time.sleep(1)
    assert slider_x() == x

    assert srv.start_sim("live")["success"] is False, "world is already running"


async def test_over_stdio(tmp_path):
    """In-process calls cannot show a child blocking on the MCP pipe (BUG-113)."""
    env = {**os.environ, "GAZEBO_MCP_DATA_DIR": str(tmp_path)}
    world = tmp_path / "w.sdf"
    world.write_text(WORLD.replace("mcp_live_test", "mcp_live_stdio"))
    server = StdioTransport(sys.executable, ["-m", "gazebo_mcp"], env=env)

    async with Client(server, timeout=30) as client:
        await client.call_tool("load_world", {"uri": str(world), "name": "w"})
        started = (await client.call_tool("start_sim", {"world_name": "w"})).data
        assert started["success"], started
        job = {"job_id": started["job_id"]}
        assert (await client.call_tool("stop_sim", job)).data["success"]


def test_failures_are_reported(sim):
    nobody = srv.apply_control(sim["job_id"], "/mcp_live/nobody", "linear: {x: 1}")
    assert nobody["success"] is False
    bad_type = srv.service_call(
        f"/world/{sim['gz_world']}/control", "gz.msgs.Nope", "gz.msgs.Boolean", "x: 1"
    )
    assert bad_type["success"] is False


@pytest.fixture
def depot(tmp_path, monkeypatch):
    # The module's own sim still runs: without this `gz model` may ask that world.
    monkeypatch.setenv("GZ_PARTITION", f"mcp_live_{os.getpid()}_{tmp_path.name}")
    monkeypatch.setattr(srv, "WORLD_DIR", tmp_path / "worlds")
    monkeypatch.setattr(srv, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(srv, "DEPOT_FILE", tmp_path / "worlds" / "registry.json")
    monkeypatch.setattr(fuel, "WORLD_DIR", tmp_path / "worlds")
    srv.WORLD_DIR.mkdir()
    srv.JOBS_DIR.mkdir()


async def test_slalom_demo(depot, monkeypatch):
    # Own world name, so a sim the user runs in empty_world is not in the way.
    world = demos.EMPTY_WORLD.replace("empty_world", "mcp_live_demo")
    monkeypatch.setattr(demos, "EMPTY_WORLD", world)
    r = await demos.run_demo(demos.RunDemoBody(demo_id="slalom_course"))
    assert r["success"], r
    try:
        cone = numbers("cone_3")
        assert cone[:3] == pytest.approx([5, 0, 0.25], abs=0.01)
        driven = srv.apply_control(r["job_id"], r["cmd_vel_topic"], "linear: {x: 0.5}")
        assert driven["success"], driven
        time.sleep(1)
        x, y, _, _, _, yaw = numbers(r["rover"])
        assert x > 0.2
        assert abs(y) < 0.05 and abs(yaw) < 0.05, "a straight command must go straight"
    finally:
        srv.stop_sim(r["job_id"])


async def test_fuel_world_and_model(depot):
    loaded = await fuel.load_from_fuel({"name": "OpenRobotics/Tugbot in Warehouse"})
    assert loaded["success"], loaded
    started = srv.start_sim(loaded["name"])
    assert started["success"], started
    try:
        url = "https://fuel.gazebosim.org/1.0/OpenRobotics/models/Ambulance"
        spawned = srv.spawn_model(url, "ambulance", started["gz_world"])
        assert spawned["success"], spawned
        missing = srv.spawn_model(f"{url}Nope", "nope", started["gz_world"])
        assert missing["success"] is False
        time.sleep(1)
        state = srv.get_state(started["job_id"])
        assert state["running"]
        assert not [e for e in state["log_errors"] if ".obj" in e], "mesh is missing"
    finally:
        srv.stop_sim(started["job_id"])


def numbers(model: str) -> list[float]:
    """x, y, z, roll, pitch, yaw of a model in the running sim."""
    out = srv._run_gz(["model", "-m", model, "-p"], 15).stdout
    rows = re.findall(r"\[(-?[\d.]+) (-?[\d.]+) (-?[\d.]+)\]", out)
    assert len(rows) >= 2, out
    return [float(v) for row in rows[:2] for v in row]
