# gazebo-mcp — Product Requirements Document

**Version**: 0.3.0  
**Status**: Active — release candidate, SOTA 94/100 self-assessed (2026-11-04)  
**Last Updated**: 2026-11-04  

## 1. Purpose

General-purpose Gazebo simulator wrapper via MCP. Load worlds, control simulations, and monitor state from any MCP client (Claude Desktop, Cursor) — designed for ROS-integrated robotics simulation and sensor-rich environments.

## 2. Scope

### In scope (v0.2 — shipped)

| Feature | Priority | Description | Status |
|---------|----------|-------------|--------|
| Sim lifecycle | P0 | start/stop/state for `gz sim` background subprocesses | ✅ done |
| World depot | P0 | load/list/rename/delete SDF world files with metadata | ✅ done |
| Topic control + services | P0 | publish via `gz topic`, list topics, arbitrary `gz service` calls | ✅ done |
| Model spawning | P1 | spawn models into running simulation | ✅ done |
| AI agentic workflows | P1 | multi-step sim orchestration via host LLM (+Ollama fallback) | ✅ done |
| Natural language control | P1 | NL → topic payloads | ✅ done |
| Conversational analysis | P1 | LLM reads sim state + logs, describes behaviour | ✅ done |
| Smart model discovery | P2 | LLM generates SDF/URDF URLs, HEAD-checks reachability | ✅ done |
| Web dashboard (12 pages) | P2 | React + Vite: Dashboard, Inbox, Simulations, Demos, Worlds, Downloads, Tools, Skills, Logging, LLM chat, Settings, Help | ✅ done |
| REST + MCP transports | P1 | FastAPI `/api/*`, `/mcp` mount with wired lifespan, `POST /api/shutdown` | ✅ done |
| CI | P1 | ruff + format + pyright + pytest + tsc + biome + vite build | ✅ done |

### Out of scope (future)

- Physics parameter tuning at runtime (Gazebo limitation)
- Multi-robot orchestration (defer to fleet-agent)
- Headless rendering capture

## 3. Architecture

```
MCP client -> FastMCP (10991) -> subprocess (gz sim)
                                   -> SDF world loaded
                                   -> physics + sensor loop
                                   -> state via process info
                                   -> topic control via gz topic
```

## 4. Tools (19 total)

### Sim Tools (13)
- `sim_status` — health check (Gazebo CLI, version, depot)
- `load_world` — load SDF world into depot
- `start_sim` — launch gz sim as background subprocess
- `stop_sim` — terminate a running simulation
- `get_state` — query simulation state and metadata
- `spawn_model` — spawn a model into running sim via gz service
- `apply_control` — publish to a Gazebo topic
- `topic_list` — list active Gazebo topics
- `service_call` — arbitrary Gazebo service calls (spawn/delete/pause/custom)
- `rename_world` — rename a depot world
- `delete_world` — DESTRUCTIVE: delete a world (refuses while in use)
- `list_worlds` — list all worlds in the depot
- `list_jobs` — list active/completed simulation jobs

### AI Tools (5)
- `agentic_sim_workflow` — multi-step orchestration via host LLM
- `natural_language_control` — NL → topic payloads
- `analyze_sim_state` — describe sim environment state
- `analyze_sim_logs` — root-cause analysis from sim stderr
- `discover_model` — suggest + HEAD-check SDF/URDF URLs from description

### Shutdown (1)
- `gazebo_shutdown` — DESTRUCTIVE: stop all sims, terminate server (confirmed=true)

## 5. Ports

| Service | Port |
|---------|------|
| FastMCP backend + HTTP | 10991 |
| Vite React frontend | 10990 |

## 6. External Dependencies

| Dependency | Purpose |
|-----------|---------|
| Gazebo (Ignition) | Simulator (Apache 2.0) |
| FastMCP | MCP server framework |
| httpx | HTTP downloads for model discovery |
| Ollama (optional) | AI fallback when ctx.sample unavailable |

## 7. Risks

| Risk | Mitigation |
|------|------------|
| gz sim not on PATH | clear error message with install link |
| Large SDF files | streaming load, timeout handling |
| Topic format mismatch | validate before publish |
