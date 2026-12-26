"""FastAPI backend for the gazebo-mcp web dashboard."""

import asyncio
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import gazebo_mcp
from gazebo_mcp.server import (
    _stop_all_sims,
    delete_world,
    get_state,
    list_jobs,
    list_worlds,
    load_world,
    mcp,
    rename_world,
    sim_status,
    start_sim,
    stop_sim,
)
from web_sota.backend.log_buffer import activity_log
from web_sota.backend.request_log import LOG_PATH, RequestLog, RequestLogMiddleware
from web_sota.backend.routes.ai import router as ai_router
from web_sota.backend.routes.demos import router as demos_router
from web_sota.backend.routes.fuel import router as fuel_router
from web_sota.backend.routes.logging import router as logging_router
from web_sota.backend.routes.mesh import router as mesh_router
from web_sota.backend.routes.settings import router as settings_router
from web_sota.backend.security import ALLOWED_ORIGINS, OriginGuard

_server_start_time = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.activity_log = activity_log
    log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
    log_dir.mkdir(exist_ok=True)
    activity_log.start_file_watch(log_dir / "server.log")
    activity_log.info("server", "Server started")
    async with mcp_app.lifespan(app):
        yield
    activity_log.info("server", "Server stopped")


app = FastAPI(title="gazebo-mcp", lifespan=lifespan)

mcp_app = mcp.http_app(path="/")

# Added before OriginGuard, so it runs inside it and sees accepted requests only.
request_log = RequestLog()
app.add_middleware(RequestLogMiddleware, log=request_log)
app.add_middleware(OriginGuard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai_router)
app.include_router(logging_router)
app.include_router(fuel_router)
app.include_router(mesh_router)
app.include_router(settings_router)
app.include_router(demos_router)

_SKILLS_DIR = Path(gazebo_mcp.__file__).parent / "skills"  # repo and packaged app alike


@app.get("/api/skills")
async def list_skills():
    if not _SKILLS_DIR.is_dir():
        return {"skills": []}
    skills = []
    for d in _SKILLS_DIR.iterdir():
        if d.is_dir() and (d / "SKILL.md").exists():
            skills.append({"name": d.name, "title": d.name.replace("-", " ").title()})
    return {"skills": skills}


@app.get("/api/skills/{skill_name}")
async def get_skill(skill_name: str):
    skill_path = _SKILLS_DIR / skill_name / "SKILL.md"
    if skill_path.exists():
        return {"name": skill_name, "content": skill_path.read_text(encoding="utf-8")}
    return {"error": "Skill not found"}, 404


@app.get("/health")
@app.get("/api/health")
def health():  # not async: sim_status runs gz and would block every other request
    status = sim_status()
    return {
        "status": "ok" if status.get("gz_available") else "degraded",
        "server": "gazebo-mcp",
        "version": "0.3.0",
        "uptime_seconds": int(time.time() - _server_start_time),
        "tool_count": 19,
        **status,
    }


@app.get("/api/v1/diagnostics")
def diagnostics():
    status = sim_status()
    return {
        "status": "ok" if status.get("gz_available") else "degraded",
        "server": "gazebo-mcp",
        "version": "0.3.0",
        "uptime_seconds": int(time.time() - _server_start_time),
        "tool_count": 19,
        "tools": [
            {"name": "sim_status"},
            {"name": "load_world"},
            {"name": "spawn_model"},
            {"name": "start_sim"},
            {"name": "stop_sim"},
            {"name": "get_state"},
            {"name": "apply_control"},
            {"name": "topic_list"},
            {"name": "service_call"},
            {"name": "delete_world"},
            {"name": "rename_world"},
            {"name": "list_worlds"},
            {"name": "list_jobs"},
            {"name": "agentic_sim_workflow"},
            {"name": "natural_language_control"},
            {"name": "analyze_sim_state"},
            {"name": "analyze_sim_logs"},
            {"name": "discover_model"},
            {"name": "gazebo_shutdown"},
        ],
        "system": {"windows": sys.platform == "win32"},
        "errors": [],
    }


@app.get(LOG_PATH)
async def recent_requests():
    return request_log.snapshot()


@app.get("/api/status")
def status():
    return sim_status()


@app.get("/api/capabilities")
async def capabilities():
    """Standard fleet shape for webapp discovery."""
    return {
        "service": "gazebo-mcp",
        "version": "0.3.0",
        "status": "ok",
        "tool_count": 19,
        "tools": [
            "sim_status",
            "load_world",
            "spawn_model",
            "start_sim",
            "stop_sim",
            "get_state",
            "apply_control",
            "topic_list",
            "service_call",
            "delete_world",
            "rename_world",
            "list_worlds",
            "list_jobs",
            "agentic_sim_workflow",
            "natural_language_control",
            "analyze_sim_state",
            "analyze_sim_logs",
            "discover_model",
            "gazebo_shutdown",
        ],
        "endpoints": [
            "/health",
            "/api/health",
            "/api/capabilities",
            "/api/status",
            "/api/worlds",
            "/api/simulations",
            "/api/llm/chat",
            "/mcp",
        ],
        "transports": ["http", "stdio"],
    }


@app.get("/api/tools")
async def list_mcp_tools():
    """Live MCP tool catalog (names, descriptions, annotations) for the Tools page."""
    tools = await mcp.list_tools()
    out = []
    for t in tools:
        ann = getattr(t, "annotations", None)
        if ann is not None and hasattr(ann, "model_dump"):
            ann = ann.model_dump()
        elif ann is not None:
            ann = {k: v for k, v in vars(ann).items() if not k.startswith("_")}
        out.append(
            {
                "name": t.name,
                "description": (t.description or "").split("\n")[0],
                "annotations": ann,
            }
        )
    return {"tools": out, "count": len(out)}


@app.get("/api/worlds")
async def worlds():
    return list_worlds()


@app.get("/api/simulations")
async def simulations():
    return list_jobs()


@app.post("/api/simulations/start")
async def sim_start(body: dict):
    return await asyncio.to_thread(
        start_sim,
        world_name=body.get("world_name", ""),
        headless=body.get("headless", True),
        extra_args=body.get("extra_args", ""),
    )


@app.post("/api/simulations/stop")
async def sim_stop(body: dict):
    return await asyncio.to_thread(stop_sim, job_id=body.get("job_id", ""))


@app.get("/api/simulations/{job_id}/state")
async def sim_state(job_id: str):
    return get_state(job_id=job_id)


@app.post("/api/shutdown")
async def api_shutdown():
    """Orderly exit for the fleet launcher: respond 200 now, exit shortly after.

    Lets long-running flows (job logs, depot writes) flush before the process
    is bounced via Restart-Service. Pattern: 200 immediately, os._exit ~500ms later.
    """
    import threading

    def _delayed_exit():
        import time as _time

        _time.sleep(0.5)
        try:
            _stop_all_sims()  # os._exit skips the atexit handler
        finally:
            os._exit(0)

    threading.Thread(target=_delayed_exit, daemon=True).start()
    return {"status": "shutting_down"}


@app.post("/api/worlds/load")
async def world_load(body: dict):
    return await asyncio.to_thread(
        load_world, uri=body.get("uri", ""), name=body.get("name", "")
    )


@app.delete("/api/worlds/{world_name}")
async def world_delete(world_name: str):
    return delete_world(name=world_name)


@app.post("/api/worlds/rename")
async def world_rename(body: dict):
    return rename_world(
        old_name=body.get("old_name", ""), new_name=body.get("new_name", "")
    )


@app.get("/api/llm/providers")
async def llm_providers():
    import httpx

    try:
        r = await asyncio.to_thread(
            httpx.get, "http://127.0.0.1:11434/api/tags", timeout=3
        )
        return {"ollama": r.json().get("models", []), "ollama_available": True}
    except Exception:
        # Ollama not reachable: report that, never a made-up model list.
        return {"ollama": [], "ollama_available": False}


@app.post("/api/llm/chat")
async def llm_chat(body: dict):
    import httpx

    try:
        resp = await asyncio.to_thread(
            httpx.post,
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": body.get("model", "llama3.2:3b"),
                "prompt": body.get("prompt", ""),
                "stream": False,
            },
            timeout=60,
        )
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


# Mount MCP HTTP (single mount; mcp_app lifespan is wired in lifespan above)
app.mount("/mcp", mcp_app)

# Serve frontend static files (if dist exists)
dist = Path(__file__).resolve().parent.parent / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")


def run_dev() -> None:
    import uvicorn

    port = int(os.environ.get("GAZEBO_MCP_PORT", "10991"))
    uvicorn.run(
        "web_sota.backend.server:app",
        host="127.0.0.1",
        port=port,
        log_level="info",
        reload=True,
    )


if __name__ == "__main__":
    if "--port" in sys.argv:
        idx = sys.argv.index("--port")
        if idx + 1 < len(sys.argv):
            os.environ["GAZEBO_MCP_PORT"] = sys.argv[idx + 1]
    run_dev()
