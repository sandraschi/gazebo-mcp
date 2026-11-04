# gazebo-mcp — TODO

## Next (ordered)

- [ ] **CUA-NSIS smoke test** — add `scripts/cua-smoke.py` + `scripts/cua-nsis-config.json` (nav_routes for the 12 routes) + `just cua-nsis-test`; see `standards/rules/cua_nsis_smoke_testing.md`
- [ ] **e2e in CI** — add a Playwright job to `.github/workflows/ci.yml` (install browsers, `just e2e`); fix `just e2e` to use the frozen-lockfile bun path instead of bare `npx`
- [ ] **Leporello pass on older list pages** — Models/Downloads/Simulations/Logging: add search + filter + sort + paginate + count per `WEBAPP_SOTA_STANDARDS.md` §III (Tools/Inbox already comply)
- [ ] **Installer version sync** — bump `native/tauri.conf.json` version to match `pyproject.toml` on the next NSIS build
- [ ] **MCP resources/prompts (optional)** — `@mcp.resource("world://{name}")` depot reads + `@mcp.prompt()` templates if a client need appears; REST already covers webapp use

## Done (2026-11-03/04 assfix)

- [x] CORS wildcard, absolute API_BASE, MCP lifespan, POST /api/shutdown
- [x] Docs stack: CONFIGURATION/DEVELOPMENT/TROUBLESHOOTING/ONBOARDING
- [x] 19-tool sync (README/TOOLS/glama/injectors/skill/LLM fallback/TOOLS/bundle prompt)
- [x] Skill rebuild, Biome debt + hook/CI gating, pyright gate
- [x] Tools + Inbox pages, Zustand store, skill-first chat, page testids
