# Gazebo Simulation Expert

Domain skill for the `gazebo-mcp` MCP server: high-fidelity physics simulation via
Gazebo Garden/Harmonic (native Linux, or WSL2 on Windows) through 19 MCP tools.
Served to agents via `GET /api/skills` and to the dashboard Skills page.

## Who should read this

- **AI agents**: use the tool catalog below directly. Prefer `sim_status()` first,
  then depot reads (`list_worlds`, `list_jobs`), then act. Chain with the
  multi-step workflows in §4 instead of improvising call sequences.
- **Humans**: the Workflows (§4) and Troubleshooting (§5) sections are written for
  the dashboard too — the same steps work by clicking (Simulations / Worlds pages).

## Tool catalog (19 tools, annotations matter)

Annotations are safety contracts: `READ_ONLY` never mutates, `MUTATING` changes
sim or depot state, `DESTRUCTIVE` deletes or terminates — confirm destructive
calls with the user first.

### Health + depot (READ_ONLY unless noted)

- `sim_status()` — Gazebo CLI availability (`gz_available`, `gz_mode` native/wsl,
  `gz_version`), depot count, active jobs. Always call first.
- `list_worlds()` — `{success, worlds, count}` from `worlds/.depot/registry.json`.
- `list_jobs()` — `{active, completed, total}`; in-memory `_jobs` plus on-disk
  `jobs/<id>/` scan, so restarted servers still report history.
- `get_state(job_id)` — `{running, return_code, pid, world_name, started_at,
  stderr_snippet}` from `metadata.json` + `runner.log`.
- `topic_list()` — live `gz topic -l`; fails cleanly when no sim runs.
- `analyze_sim_state(job_id, ctx?)` — LLM summary of state + recent controls.
- `analyze_sim_logs(job_id, ctx?)` — LLM root-cause diagnosis of `runner.log`.

### Lifecycle (MUTATING, one DESTRUCTIVE)

- `load_world(uri, name)` — local path or http(s) URL into `worlds/<name>.sdf`.
- `start_sim(world_name, headless=True, extra_args="", paused=False)` - spawns
  `gz sim` as an isolated subprocess logging to `jobs/<id>/runner.log` (never a
  pipe) and waits until its world is up. Returns `job_id` and `gz_world`, the
  world's name inside Gazebo, which often differs from the depot name. Fails if
  the world does not load or already runs. `headless=False` needs WSLg on Windows.
- `stop_sim(job_id)` — terminate (graceful, `kill` fallback) + `stop.signal`.
  Only jobs of this server process; a clean server exit stops them all.
- `spawn_model(uri, name, world="default")` - pass `gz_world` from `start_sim`
  as `world`. Remote SDF/URDF is downloaded into the depot. The world must load
  the UserCommands system.
- `service_call(service, req_type, rep_type, request, timeout=1000)` — escape
  hatch for every other Gazebo service (delete, pause, custom).
- `apply_control(job_id, topic, command)` — publish a `gz.msgs.Twist` payload;
  fails if nothing listens on the topic (check `topic_list`); persisted to
  `jobs/<id>/control.json`.
- `rename_world(old_name, new_name)` — registry key + SDF rename (sanitized).
- `delete_world(name)` — DESTRUCTIVE. Refuses while a live job uses the world.
- `gazebo_shutdown(confirmed=True)` — DESTRUCTIVE. Stops all tracked sims,
  then terminates the server. Requires `confirmed=True`.

### AI workflows (sampling first, Ollama fallback)

All five try host `ctx.sample()` and fall back to Ollama
(`GAZEBO_MCP_OLLAMA_MODEL`, default `llama3.2:3b` at `127.0.0.1:11434`).

- `agentic_sim_workflow(goal, ctx?)` - plans a multi-step tool sequence for a
  free-text goal. Runs nothing (`executed: false`): make the calls yourself.
- `natural_language_control(prompt, job_id, ctx?)` — NL → `{topic, command}`,
  publishes it, records `source: sampling|ollama` in `control.json`.
- `analyze_sim_state(job_id, ctx?)`, `analyze_sim_logs(job_id, ctx?)` — see above.
- `discover_model(description, ctx?)` — LLM-suggested Fuel/GitHub SDF/URDF URLs,
  each HEAD-checked (`reachable: bool`).

## Workflows

### W1 — First sim (smoke test)

1. `sim_status()` → expect `gz_available: true` (`gz_mode: wsl` on Windows).
   If false, stop: Gazebo is missing (see §5), nothing else will work.
2. `list_worlds()` → pick a world, or `load_world(uri, name)` for an SDF/URL.
3. `start_sim(world_name, headless=True)` → save `job_id`.
4. `get_state(job_id)` → `running: true`. `apply_control(...)` to move something.
5. `stop_sim(job_id)` → `get_state` confirms `running: false`.

### W2 — Debug a dead sim

1. `get_state(job_id)` → read `return_code` + `stderr_snippet` (last 500 chars).
2. `analyze_sim_logs(job_id)` → root-cause hypotheses + fix suggestions.
3. Fix the cause (missing SDF path? headless flag? transport clash?), `start_sim`
   again. Never restart blind — the log almost always names the cause.
4. `stop_sim` leftovers before retrying so two sims never fight over a world.

### W3 — NL drive-by

1. Active sim required (`list_jobs` → `active`). No active job: run W1 first.
2. `natural_language_control("drive forward 1m", job_id)` → inspect returned
   `topic`/`command` before trusting it — the LLM guesses message shape.
3. `get_state` / `analyze_sim_state` to confirm the effect.

## Troubleshooting

| Symptom | Cause → fix |
|---|---|
| `gz_available: false` | No `gz` on PATH and no WSL2 Gazebo. Install Garden/Harmonic (WSL2 Ubuntu on Windows); verify with `wsl -e bash -lc "command -v gz"`. |
| Sim exits instantly | Read `jobs/<id>/runner.log`: missing SDF (WSL path translation only applies when `gz_mode == wsl`), no GPU (use `headless=True`), or transport port clash. |
| `Session terminated` on `/mcp` while `/health` is 200 | Server-side lifespan regression (BUG-038 pattern): `lifespan` must enter `mcp_app.lifespan(app)`. Fixed 2026-11-03 in `web_sota/backend/server.py`. |
| Dashboard unreachable but curl 200s | Stale absolute `API_BASE` build. Rebuild so `lib/api.ts` resolves same-origin (`""`); only Tauri WebView uses the absolute URL. |
| `discover_model` all `reachable: false` | Offline Fuel/GitHub. Not a server bug — pick a local SDF. |

## Configuration

- Backend `:10991` (FastAPI + `/mcp` + REST), frontend `:10990` (Vite; proxies
  `/api`, `/health`, `/mcp`). Ports are fleet-registered — do not change.
- Depot: `worlds/` + `worlds/.depot/registry.json`. Jobs: `jobs/<id>/`
  (`metadata.json`, `runner.log`, `control.json`, `stop.signal`).
- `POST /api/shutdown` — orderly exit for the fleet launcher (200 now, exit
  ~500 ms later). `gazebo_shutdown` is the MCP-tool equivalent.
- Full knobs: `docs/CONFIGURATION.md`. First-timer path: `docs/ONBOARDING.md`.
