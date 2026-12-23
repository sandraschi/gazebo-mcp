# gazebo-mcp — Status

**Version:** 0.3.0 (release candidate)
**Updated:** 2026-12-23
**SOTA Score:** 0/100 in the cold assessment of 2026-12-22 (`docs/assess-reports/2026-12-22.md`: 0 critical, 11 high, 29 medium, 12 low). The 94/100 of 2026-11-04 was self-assessed and did not hold up. Fixes since then are listed under `Fixed 2026-12-23`; the rows below are the 2026-11-04 self-assessment and have not all been re-verified.
**Release:** none published. 0.3.0 is prepared in the tree; no installer has been built or started yet.

## Build Gates

| Gate | Status |
|------|--------|
| `ruff check src/ web_sota/backend/` | ✅ 0 errors (T20 enforced) |
| `ruff format --check` | ✅ clean |
| `pyright src/` | ✅ 0 errors (CI + `just lint` gate) |
| `ty check src/` | ✅ clean (local checker) |
| `uv run pytest tests/ -q` | ✅ 98 pass, 5 of them against a real Gazebo (skipped in CI); coverage 62% without those |
| `bun x tsc --noEmit` (web_sota) | ✅ 0 errors |
| `bun run biome:ci` (web_sota) | ✅ 0 errors (config fixed to 1.9.4 schema; CI + pre-commit gate) |
| `bun run build` (Vite) | ✅ built (CSS 25 KB, Tailwind gate passed) |
| Launcher live-probe | ✅ `/health` 200, `/api/tools` 19 entries, `POST /api/shutdown` frees port |

## Fleet Standards Compliance

| Standard | Status | Notes |
|----------|--------|-------|
| Port registration (10990/10991) | ✅ | In WEBAPP_PORTS.md, adjacent, no forbidden ports |
| Tool annotations | ✅ | All 19 tools (READ_ONLY/MUTATING/DESTRUCTIVE) |
| `glama.json` (19 tools) | ✅ | Root, names match live `list_tools()` |
| `llms.txt` + `llms-full.txt` | ✅ | 19 tools, no stale counts |
| `prefab-ui` dependency | ✅ | In pyproject.toml |
| `justfile` (serve/lint/fmt/test/mcpb-pack/...) | ✅ | + `pyright` in lint |
| `start.ps1` + `start.bat` | ✅ | Fleet engine + standalone fallback |
| `fleet-start.config.ps1` | ✅ | Kind=uvicorn, HealthPath=/health, live-proven |
| REST: `/api/health`, `/api/status` | ✅ | Fleet shape |
| REST: `/api/capabilities`, `/api/tools` | ✅ | + live catalog for Tools page |
| REST: `/api/v1/diagnostics` | ✅ | Tools, system info |
| REST: `POST /api/shutdown` | ✅ | Orderly exit, live-proven |
| MCP lifespan wiring (BUG-038) | ✅ | `mcp_app.lifespan(app)` composed |
| Browser origins | ✅ | Explicit origins only, others get 403 (`web_sota/backend/security.py`) |
| Same-origin frontend + Tauri gate | ✅ | `lib/api.ts` (`""` default, absolute only in WebView) |
| Zustand LLM store | ✅ | `web_sota/src/store/llm.ts` (LLM + Settings share it) |
| Skill-first chat | ✅ | Fetches `/api/skills/gazebo-expert`, fallback string |
| `data-testid` coverage | ✅ | Every page ≥3 (Tools/Inbox 6-7 each) |
| Dark theme | ✅ | Slate-950/Zinc, no light surfaces |
| Vite `/api`+`/health`+`/mcp` proxy | ✅ | vite.config.ts |
| Session context injection | ✅ | .cursorrules/.windsurfrules/plugin/copilot (19 tools) |
| Domain skill | ✅ | `gazebo-expert` 109 lines, 19 real tools, 3 workflows |
| Biome gate | ✅ | web_sota/biome.json + `biome:ci` + CI step + pre-commit hook |
| Pre-commit (ruff + biome) | ✅ | `.pre-commit-config.yaml`, hook materialised + proven |
| Docker support | ✅ | Dockerfile + compose (`GAZEBO_MCP_PORT/HOST`) |
| CI (ruff/format/pyright/pytest/tsc/biome/build) | ✅ | `.github/workflows/ci.yml` |
| `AGENTS.md` / `CLAUDE.md` | ✅ | 19 tools, 12 pages |
| `.env.example` | ✅ | Root, no secrets |
| `PRD.md` / `CHANGELOG.md` | ✅ | 0.3.0 RC entries |
| Docs stack | ✅ | CONFIGURATION/DEVELOPMENT/TOOLS/TROUBLESHOOTING/ONBOARDING/SETUP |
| `uv.lock` committed | ✅ | + pytest-cov, pyright in dev group |
| `.gitignore` / `.mcpbignore` / `.gitattributes` | ✅ | *.mcpb/.env/*.bak/mcpb/src covered, eol=lf |
| Tauri scaffold (`native/`) | ✅ | tauri.conf 2.x, backend.rs, capabilities, hooks.nsh, build.ps1 |

## Known Gaps

| Issue | Severity | Notes |
|-------|----------|-------|
| CUA-NSIS smoke test never run | Medium | `scripts/cua-smoke.py` and `scripts/cua-nsis-config.json` exist; the config's `feature_smoke_path` (`/api/v1/system/info`) is not a route of this backend and `bridge_ok_text` is not in the UI, so the test cannot pass as configured |
| `agentic_sim_workflow` only plans | Medium | make it run tools, or remove it |
| `native/` version sync | ✅ | tauri.conf.json 0.3.0 == pyproject 0.3.0 |
| e2e not in CI | Low | `web_sota/e2e/fleet-audit.spec.ts` exists; CI runs tsc/biome/build but no `playwright test` job |
| `just e2e` uses bare `npx` | Low | No install guard; use frozen-lockfile bunx path |
| No `@mcp.resource()` / `@mcp.prompt()` | Low | Live config via REST (`/api/skills`, `/api/capabilities`) covers the need; no carrier for prompts yet |
| Leporello on older list pages | Low | Tools/Inbox ship full search/filter/sort/paginate; Models/Downloads/Simulations/Logging predate the pattern — migrate opportunistically |

## Fixed 2026-12-23

| Finding | Fix |
|---------|-----|
| Installed app killed itself at start (`free_port` name-killed its own image) | own PID excluded; compile-checked, app not yet built or started |
| `free_port` killed whatever owned the port (three places, one elevated) | removed; a healthy holder on `/health` is attached to instead |
| Operator port 11259 belonged to devcraft | 11282, registered as `gazebo-mcp-native` in WEBAPP_PORTS.md |
| CI red since 2026-12-08: `biome` not a dependency of `web_sota` | `@biomejs/biome` 1.9.4 added as a dev dependency |
| Lint and format failures in `src/gazebo_mcp/server.py` after PR 6; `platformdirs` imported but not declared | fixed, dependency declared |
| Bundle smoke in `mcpb/pack.ps1` passed on any clean exit | now requires the MCP handshake (`scripts/smoke_stdio.py`) |
| Core sim tools: spawn and service calls always failed, sims stayed paused, failures reported as success | fixed, proven on Gazebo 10.1.0 (`tests/test_live_gazebo.py`) |
| Any website could call the backend; names could leave `worlds/` and `jobs/` | origin check and name check |
| Demos: spawned into world `default`, wrong `cmd_vel` topic, wheels turned about the wrong axis, cones all at the origin, no world on a fresh install | fixed, proven on Gazebo 10.1.0 |
| Fuel tab listed models, not worlds, and every download was a 404; spawned Fuel models lacked their meshes | fixed, proven against the live Fuel server |
