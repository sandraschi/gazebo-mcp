# Troubleshooting — gazebo-mcp

## Gazebo not found (`gz_available: false`)

1. `sim_status()` reports `gz_mode: null`. Install Gazebo Garden/Harmonic (native Linux) or inside WSL2 (`wsl -e bash -lc "command -v gz"` must print a path).
2. Windows native Gazebo is effectively unsupported — the server auto-prefers `wsl -e gz`. Do not put a fake `gz.bat` on PATH; `_detect_gz_version` will report `unknown` and `start_sim` will fail at spawn.

## Sim starts then immediately stops

- Read `jobs/<job_id>/runner.log` (or `analyze_sim_logs(job_id=...)`). Common: missing SDF path (WSL path translation — server translates via `_to_wsl_path` only when `GZ_MODE == "wsl"`), missing GPU for rendering (use `headless=True`), or port clash on the gz-transport master.
- `get_state(job_id=...)` returns `running`, `return_code`, and the last 500 chars of the log.

## Dashboard shows backend unreachable but curl 200s

- The dashboard uses same-origin `/api/...` via the vite proxy in dev. If you opened the frontend on a LAN/Tailscale hostname, an old absolute `API_BASE` build is the cause — rebuild (`bun run build`) so `lib/api.ts` resolves to `""`. Do not widen CORS to cover dev hostnames; fix the URL.
- A 403 `Origin not allowed` means the page was opened under a host name the backend does not know, e.g. `http://goliath:10990`. Allowed by default: localhost/127.0.0.1 on the frontend and backend ports, and Tauri. Add others with `GAZEBO_MCP_ALLOWED_ORIGINS`; the check exists because any website could otherwise start programs and write files through the backend.

## MCP client: `Session terminated` on /mcp while /health is 200

- The FastAPI `lifespan` must enter `mcp_app.lifespan(app)` (BUG-038). If a deploy regresses to a bare `yield` lifespan, every real `/mcp` call 404s/terminates while health stays green. Fix in `web_sota/backend/server.py`, not in CORS.

## Shutdown hangs the fleet launcher

- `POST /api/shutdown` must return 200 immediately and exit ~500ms later. If the launcher falls back to hard `Restart-Service`, check the route exists (it was added 2026-11-03) and that no `stop.signal` consumer blocks the event loop.
