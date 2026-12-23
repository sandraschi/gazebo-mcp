"""Other websites must not be able to use the backend through the user's browser."""

import pytest
from fastapi.testclient import TestClient

import web_sota.backend.server as backend

client = TestClient(backend.app)

FOREIGN = [
    "https://evil.example.com",
    "http://evil",
    "null",
    "http://localhost.evil.com",
    "http://127.0.0.1:10990.evil.com",
]
OWN = [
    "http://127.0.0.1:10990",
    "http://localhost:10990",
    "http://127.0.0.1:10991",
    "http://tauri.localhost",
    "tauri://localhost",
]


@pytest.mark.parametrize("origin", FOREIGN)
def test_foreign_origin_gets_no_cors_grant(origin):
    r = client.options(
        "/api/worlds/load",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize("origin", FOREIGN)
def test_foreign_origin_request_is_refused(origin):
    """CORS does not stop a simple POST from reaching the server; this must."""
    r = client.post("/api/simulations/stop", json={}, headers={"Origin": origin})
    assert r.status_code == 403
    assert client.post("/mcp/", headers={"Origin": origin}).status_code == 403


@pytest.mark.parametrize("origin", OWN)
def test_own_origins_work(origin):
    r = client.post("/api/simulations/stop", json={}, headers={"Origin": origin})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin


def test_clients_without_origin_work():
    assert client.post("/api/simulations/stop", json={}).status_code == 200


def test_fuel_name_cannot_leave_the_depot():
    r = client.post("/api/fuel/load", json={"name": "a/..\\..\\escaped"})
    assert r.json()["success"] is False
    assert "name" in r.json()["error"].lower()
