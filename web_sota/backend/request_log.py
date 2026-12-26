"""Requests the dashboard pages actually got through (GET /api/v1/request-log).

The installer smoke test (scripts/cua-smoke.py) compares ``count`` before and
after it clicks through the installed app, to prove that the pages' fetches reach
this backend. Only requests with an Origin header count: a page always sends one
to a backend on another origin, a probe by a script does not.
``count`` is the running total, so it stays comparable after the buffer wraps.
"""

import time
from collections import deque
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOG_PATH = "/api/v1/request-log"


class RequestLog:
    """Total number of page requests and the most recent 200."""

    def __init__(self) -> None:
        self.count = 0
        self.entries: deque[dict[str, Any]] = deque(maxlen=200)

    def add(self, entry: dict[str, Any]) -> None:
        self.count += 1
        self.entries.append(entry)

    def snapshot(self) -> dict[str, Any]:
        return {"count": self.count, "requests": list(self.entries)}


class RequestLogMiddleware:
    """Pure ASGI, so streamed responses pass through untouched."""

    def __init__(self, app: ASGIApp, log: RequestLog) -> None:
        self.app = app
        self.log = log

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        origin = b""
        if scope["type"] == "http" and scope["path"] != LOG_PATH:
            origin = dict(scope["headers"]).get(b"origin", b"")
        if not origin:
            await self.app(scope, receive, send)
            return
        entry: dict[str, Any] = {
            "ts": time.time(),
            "method": scope["method"],
            "path": scope["path"],
            "origin": origin.decode("latin-1"),
            "status": -1,
        }
        self.log.add(entry)

        async def _send(message: Message) -> None:
            if message["type"] == "http.response.start":
                entry["status"] = message["status"]
            await send(message)

        await self.app(scope, receive, _send)
