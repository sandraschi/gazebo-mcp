# Development — gazebo-mcp

## Layout

- `src/gazebo_mcp/server.py` — all 19 MCP tools (single module; annotations `_READ_ONLY`/`_MUTATING`/`_DESTRUCTIVE`)
- `src/gazebo_mcp/__main__.py` — `python -m gazebo_mcp` stdio entry
- `web_sota/backend/server.py` — FastAPI app (REST + `/mcp` mount with wired lifespan + `/api/shutdown`)
- `web_sota/src/` — Vite React dashboard (same-origin `API_BASE`, Tauri gate in `lib/api.ts`)
- `tests/` — pytest suite (22 tests; coverage gate `--cov-fail-under=40`)
- `worlds/` + `jobs/` — runtime data (gitignored)

## Commands

- `just serve` — run MCP server (stdio)
- `just lint` / `just fmt` / `just fix` — ruff (T20 enforced)
- `just test` — pytest with coverage
- `just e2e` — Playwright (web_sota)
- `just mcpb-pack` — build the Claude Desktop bundle via `mcpb/pack.ps1` (wipe + fresh-copy `src/` → `mcpb/src/`)
- `just bootstrap` — `uv sync --group dev` + `pre-commit install`

## Conventions

- Every tool returns `{success, message?, ...}` dialogic shape with `## Return Format` + `## Examples` in the docstring.
- New tool? Update in the same commit: `server.py`, backend `diagnostics`/`capabilities` lists, `docs/TOOLS.md`, `README.md` tool table, `glama.json`, session-injection texts (`.cursorrules`, `hooks/hooks.json`).
- Version convention: `pyproject.toml` == `glama.json` == backend `version` strings == `mcpb/manifest.json` == `web_sota/package.json` == `native/tauri.conf.json` == `.claude-plugin/plugin.json` (0.3.0). Bump all seven together; tag `vX.Y.Z` without suffix.
- Windows: Gazebo runs via WSL2 (`wsl -e gz`); GUI mode renders through WSLg. `start_sim` logs to `jobs/<id>/runner.log` (never PIPE — undrained pipes deadlock chatty sims).
