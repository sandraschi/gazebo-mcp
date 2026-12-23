"""The sim tools against a real Gazebo. Skipped where none is installed (CI)."""

import os
import re
import sys
import time

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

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
