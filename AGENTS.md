# gazebo-mcp — Agent Instructions

## Overview
gazebo-mcp is an MCP server that wraps Gazebo (Ignition) simulation. It manages
world loading, sim lifecycle, and topic-based control via 19 MCP tools.

## Key Patterns
- **World depot**: SDF files in `worlds/`, tracked via `.depot/registry.json`
- **Job isolation**: Each `gz sim` subprocess has its own job dir in `jobs/<id>/`
- **Topic control**: `apply_control` publishes to Gazebo topics via `gz topic`
- **AI fallback**: All AI tools try `ctx.sample()` first, then Ollama

## File Organization
- `src/gazebo_mcp/server.py` — all 19 tools
- `src/gazebo_mcp/skills/gazebo-expert/SKILL.md` — domain skill (served via `/api/skills`)
- `web_sota/backend/server.py` — FastAPI with REST wrappers + static file serving
- `web_sota/src/pages/` — 12 React page components (Dashboard, Inbox, Simulations, Demos, Models, Downloads, Tools, Skills, Logging, LLM, Settings, Help)
- `web_sota/src/store/llm.ts` — global LLM provider/model state (Zustand)
- `web_sota/src/lib/api.ts` — same-origin API base with Tauri gate
- `native/` — Tauri 2.x scaffold (backend.rs, tauri.conf.json, NSIS hooks)
- `tests/` — pytest test suite


## Fleet rules: line endings and branches

- Line endings are LF only (UTF-8, no BOM); only `.bat` and `.cmd` keep CRLF. The repo's
  `.gitattributes` (`* text=auto eol=lf`) and `.editorconfig` enforce this; do not remove or
  loosen them. If a tool wrote CRLF, convert your own files back to LF before committing, and
  never commit a whole-file line-ending diff.
- One trunk: work on the default branch. Do not leave `agent/*`, feature or WIP branches behind.
  If a risky change needs isolation, use a short-lived branch or worktree, rebase it onto the
  trunk, merge it and delete it before you finish.
- Before pushing, `git fetch` and rebase onto the remote trunk. Never force-push the trunk.
- Full rules: `mcp-central-docs/templates/agent_kit/AGENTS.md` and
  `mcp-central-docs/standards/GIT_AND_GITHUB.md`.
