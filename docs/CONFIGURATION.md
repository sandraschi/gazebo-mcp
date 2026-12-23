# Configuration — gazebo-mcp

All knobs in one place. Copy `.env.example` to `.env` for local overrides (never commit `.env`).

| Var | Default | Purpose |
|-----|---------|---------|
| `GAZEBO_MCP_OLLAMA_MODEL` | `llama3.2:3b` | Ollama fallback model for AI tools when `ctx.sample()` is unavailable |
| `GAZEBO_MCP_PORT` / `WEB_PORT` | `10991` | Backend port (fleet-start `BackendPort`; `VITE_API_TARGET` points the dev frontend here) |
| `VITE_PORT` | `10990` | Frontend dev port (vite.config.ts server.port) |
| `GAZEBO_MCP_TAURI` | unset | Set by the Tauri sidecar (`native/src/backend.rs`) for the desktop build |
| `GAZEBO_MCP_ALLOWED_ORIGINS` | unset | Extra browser origins that may call the backend, comma-separated (e.g. `http://goliath:10990` to open the dashboard from another device). All others get 403 |

World depot: `worlds/` + `worlds/.depot/registry.json` (SDF files). Jobs: `jobs/<id>/` (`metadata.json`, `runner.log`, `control.json`, `stop.signal`). Ports 10990/10991 are registered in `mcp-central-docs/operations/WEBAPP_PORTS.md` — never hardcode another port; claim via `fleet-gate/claim_ports.py`.

HTTP daemon + stdio proxy: the backend (`web_sota/backend/server.py`) serves `/health`, `/api/*`, and `/mcp`. The MCP stdio entry (`python -m gazebo_mcp`) is stateless; no SQLite/LanceDB proxy pattern applies (depot is JSON files, not a DB).
