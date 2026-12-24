"""The request log proves that the installed app's pages reach the backend."""

from pathlib import Path

from fastapi.testclient import TestClient

from web_sota.backend.request_log import LOG_PATH
from web_sota.backend.server import app

APP = {"Origin": "http://tauri.localhost"}


def test_only_accepted_page_requests_are_counted():
    client = TestClient(app)
    before = client.get(LOG_PATH).json()["count"]

    client.get("/api/capabilities")  # a script, no Origin
    client.get(LOG_PATH, headers=APP)  # reading the log
    refused = client.get("/api/capabilities", headers={"Origin": "https://evil.test"})
    assert refused.status_code == 403
    assert client.get(LOG_PATH).json()["count"] == before

    assert client.get("/api/capabilities", headers=APP).status_code == 200
    log = client.get(LOG_PATH).json()
    assert log["count"] == before + 1
    last = log["requests"][-1]
    assert (last["path"], last["origin"], last["status"]) == (
        "/api/capabilities",
        APP["Origin"],
        200,
    )


def test_skills_come_from_the_installed_package():
    """A path relative to the repo is empty in the packaged app."""
    import gazebo_mcp
    from web_sota.backend import server

    assert server._SKILLS_DIR.parent == Path(gazebo_mcp.__file__).parent
    skills = TestClient(app).get("/api/skills").json()["skills"]
    assert "gazebo-expert" in [s["name"] for s in skills]
