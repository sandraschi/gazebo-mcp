# Onboarding — gazebo-mcp

First-timer path from zero to a running sim in ~10 minutes.

## What you need (and what it costs)

- **Gazebo Garden or Harmonic** — free, open source ([gazebosim.org](https://gazebosim.org)). On Windows: install inside WSL2 Ubuntu (`wsl --install`, then the Gazebo apt repo). No license, no account. Verify: `wsl -e bash -lc "gz sim --version"`.
- **Ollama (optional, free)** — only for the AI tools (`agentic_sim_workflow`, `natural_language_control`, `analyze_*`, `discover_model`) when your MCP host has no sampling. Install from [ollama.com](https://ollama.com), then `ollama pull llama3.2:3b`. Without any LLM the sim tools (`sim_status`, `load_world`, `start_sim`, `stop_sim`, `get_state`, `apply_control`, ...) all work; only the analysis helpers return `LLM unavailable`.
- **Docker (optional)** — `docker-compose.yml` runs Gazebo headless without touching your WSL distro. Not required.

## Sanity check

```powershell
uv sync --group dev
uv run python -m gazebo_mcp   # stdio; Ctrl+C to stop
.\start.ps1 -NoBrowser         # backend :10991 + frontend :10990
Invoke-WebRequest http://127.0.0.1:10991/health -UseBasicParsing
```

Expect `{"status": "ok"|"degraded", ...}` — `degraded` with `gz_available: false` means the dashboard is up but Gazebo itself is missing (see docs/TROUBLESHOOTING.md).

## First sim

1. Open `http://127.0.0.1:10990/` — Dashboard hero shows Gazebo status, depot count, active jobs.
2. Worlds page → load the bundled empty world (or any `.sdf` path/URL).
3. Simulations page → Start (headless on), then Get State. Stop when done — `stop_sim` writes `stop.signal` so the job never dangles.

## Pitfalls

- **WSL2 path translation is automatic** (`C:\...` → `/mnt/c/...`) only when Gazebo was found via WSL. If you installed a Windows `gz.exe` shim, remove it from PATH.
- **Headless first.** GUI mode (`headless=False`) needs WSLg; on headless servers it crashes instantly. The log at `jobs/<id>/runner.log` tells you which.
- **Fuel downloads need network.** `discover_model` checks its suggested URLs first; offline = `reachable: false`, not an error in your setup. The Worlds page lists Fuel *worlds*; spawn a Fuel *model* with `spawn_model` and its URL (`https://fuel.gazebosim.org/1.0/<owner>/models/<name>`).
