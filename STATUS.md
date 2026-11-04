# gazebo-mcp — Status

**Version:** 0.2.0
**Updated:** 2026-11-04
**SOTA Score:** 94/100 self-assessed (assfix 2026-11-03 + deferred close-out 2026-11-04; cold-context rescore recommended)

## Build Gates

| Gate | Status |
|------|--------|
| `ruff check src/ web_sota/backend/` | ✅ 0 errors (T20 enforced) |
| `ruff format --check` | ✅ clean |
| `pyright src/` | ✅ 0 errors (CI + `just lint` gate) |
| `ty check src/` | ✅ clean (local checker) |
| `uv run pytest tests/ -q` | ✅ 22/22 pass (coverage floor 30%, at 32.7%) |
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
| CORS (credentials-safe) | ✅ | Explicit origins + unconditional regex, no `*` |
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
| `PRD.md` / `CHANGELOG.md` | ✅ | 0.2.0 + Unreleased entries |
| Docs stack | ✅ | CONFIGURATION/DEVELOPMENT/TOOLS/TROUBLESHOOTING/ONBOARDING/SETUP |
| `uv.lock` committed | ✅ | + pytest-cov, pyright in dev group |
| `.gitignore` / `.mcpbignore` / `.gitattributes` | ✅ | *.mcpb/.env/*.bak/mcpb/src covered, eol=lf |
| Tauri scaffold (`native/`) | ✅ | tauri.conf 2.x, backend.rs, capabilities, hooks.nsh, build.ps1 |

## Known Gaps

| Issue | Severity | Notes |
|-------|----------|-------|
| No CUA-NSIS smoke test | Medium | `scripts/cua-smoke.py` + `cua-nsis-config.json` + `just cua-nsis-test` missing; README no longer claims one |
| `native/` version 0.1.0 vs pyproject 0.2.0 | Low | Installer version sync (bump together on next NSIS build) |
| e2e not in CI | Low | `web_sota/e2e/fleet-audit.spec.ts` exists; CI runs tsc/biome/build but no `playwright test` job |
| `just e2e` uses bare `npx` | Low | No install guard; use frozen-lockfile bunx path |
| No `@mcp.resource()` / `@mcp.prompt()` | Low | Live config via REST (`/api/skills`, `/api/capabilities`) covers the need; no carrier for prompts yet |
| Leporello on older list pages | Low | Tools/Inbox ship full search/filter/sort/paginate; Models/Downloads/Simulations/Logging predate the pattern — migrate opportunistically |
