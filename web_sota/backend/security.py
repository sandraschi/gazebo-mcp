"""Keeps other websites from using this backend through the user's browser.

The backend has no login and can start programs and write files, so only its own
pages may call it. Explicit origins only: WEBAPP_SOTA_STANDARDS section VII.
"""

import os

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

_PORTS = {"10990", "10991", os.environ.get("GAZEBO_MCP_PORT") or "10991"}

ALLOWED_ORIGINS = [
    *(f"http://{host}:{p}" for host in ("127.0.0.1", "localhost") for p in _PORTS),
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    # Opening the dashboard under another host name (LAN, Tailscale) is opt-in.
    *os.environ.get("GAZEBO_MCP_ALLOWED_ORIGINS", "").replace(",", " ").split(),
]


class OriginGuard:
    """Refuses requests that a page of another origin sent.

    CORS only hides the response: a simple cross-site POST still reaches the
    server and takes effect. Clients that are not browsers send no Origin header.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            origin = dict(scope["headers"]).get(b"origin")
            if origin is not None and origin.decode("latin-1") not in ALLOWED_ORIGINS:
                response = JSONResponse({"error": "Origin not allowed"}, 403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
