# Changelog

## 0.3.0 (2026-12-24)

First release with a Windows installer and a Claude Desktop bundle.

- Release hardening: native operator port 11282 (registered as gazebo-mcp-native in WEBAPP_PORTS.md; was dev port 10991), backend `free_port` poll loop matches its 240s message, Tauri CSP + frontend gate follow the operator port
- Version sync: pyproject/glama/manifest/backend/web/tauri/plugin/native crate all 0.3.0.
- Fixed (2026-12-23): the installed app no longer kills itself at start (`free_port` excluded its own process from the kill by image name) and no longer kills whatever process owns its port; a healthy backend on the port is attached to instead
- Fixed (2026-12-23): `@biomejs/biome` is a dev dependency of `web_sota` (CI failed on `biome: command not found` since 2026-12-08); `platformdirs` declared as a dependency; lint and format clean again after PR #6
- Changed (2026-12-23): `mcpb/pack.ps1` no longer accepts a bare clean exit of the packaged entry point; it runs the MCP handshake (`scripts/smoke_stdio.py`, new `just smoke-stdio`) against the unpacked bundle
- Fixed (2026-12-23): `spawn_model` and `service_call` failed on every call (missing `-s`, braces around the request). Proven against Gazebo 10.1.0 in `tests/test_live_gazebo.py`
- Fixed (2026-12-23): `start_sim` left physics paused with no working way to unpause; it now runs unless `paused=True`, waits until the world is up and returns `gz_world`
- Fixed (2026-12-23): failures reported as success: worlds that do not load, unanswered or refused service calls, topics nobody listens to, `stop_sim` on jobs of an earlier server, empty Ollama replies, `natural_language_control` publishing. The Simulations page now shows start/stop errors
- Fixed (2026-12-23): `natural_language_control` could not parse commands with nested braces
- Fixed (2026-12-23): demos spawn into the world they started, work on a fresh install (the empty world is built in), report the topic the rover listens on, and stop their sim if a spawn fails. The rover drives straight and the slalom cones stand 1 m apart
- Fixed (2026-12-23): the Fuel tab lists worlds (it listed models, which cannot be started) and downloads them; the old address was always a 404. A failed download no longer replaces an existing world
- Fixed (2026-12-23): `spawn_model` with a Gazebo Fuel URL fetches the whole model; before, it spawned without meshes and reported success
- Changed (2026-12-23): `GET /api/fuel` returns `worlds` (was `models`); demo rovers and cones are kept with their job instead of being listed as worlds
- Changed (2026-12-23): `agentic_sim_workflow` returns `plan` and `executed: false` instead of claiming "Workflow completed" (`plan_and_result` is gone); it never ran tools
- Changed (2026-12-23): sims are stopped when the server exits cleanly, since no later server can stop them
- Security (2026-12-23): any website could call the backend from the user's browser. Only the app's own origins are accepted now, others get 403 (opt in with `GAZEBO_MCP_ALLOWED_ORIGINS`)
- Security (2026-12-23): world names and job ids could point outside `worlds/` and `jobs/` (`../../x`); they are rejected
- Fixed (2026-12-24): closing the installed app left its backend running (only the PyInstaller bootloader was ended); the whole process tree is stopped now
- Fixed (2026-12-24): the packaged backend carries the modules and package metadata FastMCP loads at run time
- Fixed (2026-12-24): `server.py`, the bundle's declared entry point, did nothing when run directly; it starts the stdio server
- Fixed (2026-12-24): the Dashboard kept "Loading..." when it opened before the backend was up; status is refreshed every 5 seconds
- Fixed (2026-12-24): the Skills page was empty in the installed app (the path only existed in the repo); Settings shows the port in use
- Fixed (2026-12-24): checking Gazebo no longer blocks every other request, so pages do not hang on "Loading..."
- Fixed (2026-12-24): the installed app opened a terminal window for every Gazebo command and took the focus with it
- Added (2026-12-24): `GET /api/v1/request-log`, the requests the app's pages got through (used by the installer smoke test, now current with the fleet template)
- User data files are saved under the user's data folder when installed (PR #6, Pavel Petrykin)
- Deferred close-out (issues #1-#3) + full docs sync (see Unreleased sections below, now folded in)

## [Unreleased] (deferred close-out 2026-11-04)
- Closed assfix issues #1-#3: rebuilt `gazebo-expert` skill (109 lines, 19 real tools, 3 workflows); Biome debt cleared (53 findings fixed or suppressed-with-reason) with pre-commit hook + CI `biome:ci` step live; added Tools + Inbox pages, Zustand `store/llm.ts`, skill-first chat, page testids (all pages >=3)
- Pyright gate added (`just lint`, CI) — src/ is 0-error clean; ty stays as local checker
- Live-verified launcher contract: `/health` 200 (tool_count 19, gz_available true), `/api/tools` 19 entries, `POST /api/shutdown` frees the port
- Doc sync: `docs/TOOLS.md` + `gazebo_shutdown` section, `CLAUDE.md`/`STATUS.md`/README 19-tool counts, `system.md` bundle prompt 14→19 with 5 missing tool entries
- Corrected 2026-11-03 assess report: earlier `Select-String` greps lacked `-Recurse` (5.1 has no such param), understating testids and chat-page completeness — see correction note in report

## [Unreleased] (assfix 2026-11-03)
- Security: CORS `allow_origins=["*"]` replaced with explicit origins + unconditional regex (credentials-safe)
- Frontend: `API_BASE` same-origin by default, absolute only behind Tauri gate (`lib/api.ts`)
- Backend: MCP lifespan wired (`mcp_app.lifespan`), `POST /api/shutdown` for orderly launcher restarts
- Tool sync: documented 19 live tools everywhere (README, TOOLS.md, glama.json, session injectors); was 14
- Docs: added `docs/CONFIGURATION.md`, `docs/DEVELOPMENT.md`, `docs/TROUBLESHOOTING.md`, `docs/ONBOARDING.md`
- Gates: ruff `T20` enforced, coverage floor 30% (`pytest-cov`), `just fmt` + `just mcpb-pack`, `biome:ci`/`check` scripts, fixed `biome.json` schema for Biome 1.9.4 (was unloadable: `preset`/`includes`/unknown a11y keys), `.gitattributes` (lf)
- Deferred: `skillbuild gazebo-mcp` (runt+stale sole skill), Inbox/Tools/Chat pages, Zustand store, data-testid sweep, Biome hook+CI gating (53-error lint debt catalogued; needs dedicated biome-clean pass — config now loads so `bun run biome:ci` reports it)

## [Unreleased] (assfix 2026-10-02, first full pass)
- Launcher fix: `WorkDir` + dual `PythonPath` in fleet config (`server:app` was unimportable)
- `gazebo_shutdown` tool (stops sims first) + `GET /api/capabilities`; diagnostics updated to 15 tools
- Standard annotation hint shapes; `Context | None` + asserts (ty clean); union `.lower()` coercion
- `.gitignore`: `reports/`, `*.bak.*`; restored `scripts/mcpb-pack.ps1` as shim to `mcpb/pack.ps1`

## 0.2.0 (2026-07-04)

Full fleet certification: NSIS build pipeline, standard compliance, session injection, Biome, Docker.

### NSIS/Tauri Build Pipeline
- Created `run_server.py` — dual-transport entry point (HTTP when GAZEBO_MCP_PORT set, stdio otherwise)
- Created `gazebo-mcp-backend.spec` — PyInstaller spec with strip=False, upx=False, noarchive=True
- Fixed `tauri.conf.json`: frontendDist path, CSP port, bundled .env.example instead of .env
- Fixed `backend.rs`: port 10700→10991, hardened free_port() with multi-layer kill loop
- Fixed `build.ps1`: entry-point gate, frozen binary smoke test, size gate (>= 5 MB)
- Created `.env.example` — safe template for user credentials

### Standard Compliance
- Added tool annotations (READ_ONLY / MUTATING) to all 14 tools
- Created `glama.json` for Glama MCP registry
- Created `llms-full.txt` — comprehensive LLM documentation
- Added `prefab-ui>=0.14.0` to core dependencies
- Added `GET /api/v1/diagnostics` endpoint for CUA smoke testing
- Fixed `/api/health` to return standard fleet format (version, uptime_seconds, tool_count)
- Added CORS origins for Tauri WebView (tauri://localhost)

### Critical Bug Fixes
- Fixed `start.bat` — had literal `\n` instead of newlines, couldn't execute
- Removed cargo-cult `mujoco` dependency from pyproject.toml
- Fixed doubled description text
- Fixed orphaned recipe in justfile
- Created `tsconfig.json` (was missing entirely)
- Fixed `regex=`→`pattern=` deprecations in logging routes

### Web Dashboard
- Ctrl+Scroll zoom with localStorage persistence (`useZoom` hook)
- Skills page with REST endpoint (`GET /api/skills`, `GET /api/skills/{name}`)
- `color-scheme: dark` CSS for native form controls
- Added `/mcp` proxy in Vite config
- `data-testid` attributes on sidebar and app shell
- Help page dark theme fixes

### Repository
- Session context injection: `.claude-plugin/`, `.cursorrules`, `.windsurfrules`, `.github/copilot-instructions.md`
- Biome JS/TS linting config (`web_sota/biome.json`) with CI integration
- Pre-commit config (`.pre-commit-config.yaml` with ruff)
- Dockerfile + docker-compose.yml for containerized deployment
- CI improvements: push/PR triggers, nightly schedule, tsc + biome + vite build steps
- **Gazebo Fuel browser**: `GET /api/fuel`, `GET /api/fuel/tags`, `POST /api/fuel/load` with tag/category filtering, search, description, download stats
- Worlds page now has two tabs: Local Depot + Gazebo Fuel with category dropdown and one-click download
- Fixed Fuel API path (`/1.0/models` — was using wrong `/api/v1/models` that returned 404)
- 22 pytest tests passing, tsc --noEmit clean, Vite build clean

## 0.2.0-alpha (2026-06-11)

- Initial release: 14 MCP tools (9 sim + 5 AI)
- Sim tools: sim_status, load_world, start_sim, stop_sim, get_state, spawn_model, apply_control, list_worlds, list_jobs
- AI tools: agentic_sim_workflow, natural_language_control, analyze_sim_state, analyze_sim_logs, discover_model
- World depot: SDF management with .depot/registry.json
- Job isolation: per-simulation subprocess lifecycle
- Web dashboard: Vite + React at 10990
- docs/GAZEBO_VS_OTHERS.md — comparison with MuJoCo, Isaac Sim, PyBullet
- PRD.md, CHANGELOG.md, AGENTS.md, CLAUDE.md
- Fleet-standard port registration (10990/10991)
- llms.txt for Claude Desktop discovery
- start.ps1, start.bat, justfile, pyproject.toml
- GitHub CI with ruff lint + pytest on push/PR
