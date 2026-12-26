# gazebo-mcp

**Gazebo[^1] simulation via MCP[^2]. Load SDF[^3] worlds, spawn models, control via ROS 2 topics — through 19 MCP tools with AI workflows, a web dashboard, and a Tauri/NSIS native installer.**

[![CI](https://github.com/sandraschi/gazebo-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/sandraschi/gazebo-mcp/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![FastMCP](https://img.shields.io/badge/FastMCP-3.4-blue)](https://github.com/jlowin/fastmcp)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

gazebo-mcp bridges Gazebo Garden/Harmonic with the MCP ecosystem. Load any SDF/URDF world, spawn models at runtime, start and stop physics, read simulation state, and publish control commands via ROS 2 topics — all through MCP tools. The server manages a world depot, a job queue, and integrates with the fleet simulation pipeline.

Built for the fleet simulation pipeline: gazebo-mcp provides a high-fidelity physics backend consumed by unitree-mcp, limx-robotics-mcp, and other robot-specific fleet MCPs for multi-robot scenarios, sensor simulation, and environment interaction.

**New in 0.3.0:** Windows installer and Claude Desktop bundle, spawning, service calls and demos that work on Gazebo 10, Fuel world downloads, failures reported as failures, and a backend that only its own pages may call. Details in the [changelog](CHANGELOG.md).

**Since 0.2.0:** Tool annotations (READ_ONLY/MUTATING/DESTRUCTIVE), Ctrl+Scroll zoom, Skills page, `/api/v1/diagnostics` endpoint, Tauri/NSIS scaffold with build script (`native/`), session context injection (`.cursorrules` + plugin), Biome JS/TS linting, Docker support, Gazebo Fuel browser with tag/category filtering and one-click download.

## Table of Contents

- [Quick Start](#quick-start)
- [Tools](#tools)
- [Web Dashboard](#web-dashboard)
- [Architecture](#architecture)
- [Documentation](#documentation)
- [Ports](#ports)
- [Footnotes](#footnotes)

## Quick Start

**Windows app (default):** download `gazebo-mcp-0.3.0-setup.exe` from [Releases](https://github.com/sandraschi/gazebo-mcp/releases/latest) and run it. It installs the dashboard and its backend for your user account. The installer is unsigned, so Windows SmartScreen warns: click **More info > Run anyway**.

**Claude Desktop only:** download `gazebo-mcp-0.3.0.mcpb` from the same page and install it under Settings > Extensions. It adds the 19 tools, not the dashboard, and needs Python with the packages listed in [INSTALL.md](INSTALL.md#2-mcpb-bundle-claude-desktop-only).

Both need Gazebo itself (on Windows inside WSL2); see [INSTALL.md](INSTALL.md). To run from source, see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#run-from-source).

## Tools

All 19 tools are annotated with READ_ONLY, MUTATING, or DESTRUCTIVE for agent safety.

| # | Tool | Annotation | Description |
|---|------|-----------|-------------|
| 1 | `sim_status` | READ_ONLY | Health check — Gazebo availability, active worlds, job queue depth |
| 2 | `load_world` | MUTATING | Load an SDF world file into the world depot |
| 3 | `spawn_model` | MUTATING | Spawn a model into a running Gazebo simulation |
| 4 | `start_sim` | MUTATING | Start physics stepping in a loaded world |
| 5 | `stop_sim` | MUTATING | Stop a running simulation |
| 6 | `get_state` | READ_ONLY | Read model poses, joint states, sensor data via Gazebo topics |
| 7 | `apply_control` | MUTATING | Publish control commands (velocity, torque, position) via ROS 2 |
| 8 | `topic_list` | READ_ONLY | List all active Gazebo topics in the running simulation |
| 9 | `service_call` | MUTATING | Call an arbitrary Gazebo service (spawn, delete, pause, custom) |
| 10 | `delete_world` | DESTRUCTIVE | Delete a world from the depot (refuses while a live sim uses it) |
| 11 | `rename_world` | MUTATING | Rename a depot world (registry key + SDF file) |
| 12 | `list_worlds` | READ_ONLY | List all worlds in the depot |
| 13 | `list_jobs` | READ_ONLY | List active and completed simulation jobs |
| 14 | `agentic_sim_workflow` | MUTATING | Plan a multi-step Gazebo workflow via LLM sampling (runs no tools) |
| 15 | `natural_language_control` | MUTATING | Control the sim via natural language ("move the robot forward 1m") |
| 16 | `analyze_sim_state` | READ_ONLY | State analysis — contact forces, joint limits, odometry drift |
| 17 | `analyze_sim_logs` | READ_ONLY | Parse Gazebo server logs for warnings and errors |
| 18 | `discover_model` | MUTATING | Search and suggest SDF/URDF model URLs (Fuel + GitHub) |
| 19 | `gazebo_shutdown` | DESTRUCTIVE | Stop active sims and terminate the server (confirmed=true) |

[Full tool reference →](docs/TOOLS.md)

## Web Dashboard

12-page React + Vite dashboard at `http://localhost:10990`:

| Page | Features |
|------|----------|
| **Dashboard** | KPI cards (Gazebo, worlds, jobs, server status), Quick AI Workflow input, Active Jobs list |
| **Inbox** | Live activity feed from the backend log buffer with search, level/kind filter, sort, pagination |
| **Simulations** | Start/stop sims, world selection, headless toggle, AI analyze |
| **Worlds** | Load from URL/path, list with metadata, two tabs: Local Depot + Gazebo Fuel browser with tag/category filtering, search, and one-click download |
| **Tools** | Live MCP tool catalog (19 tools, annotations) with search, filter, sort, pagination |
| **Skills** | Browse and load the Gazebo expert skill for agent guidance |
| **Logging** | Log viewer with filters, tail mode, export JSON/CSV |
| **LLM** | Chat with provider/model selectors, quick action cards |
| **Settings** | World dir, jobs dir, LLM provider/model config |
| **Help** | 6-tab help: Newbie start, Gazebo online, Fleet worlds, Tools, Setup, Troubleshooting (dark-themed) |

AI features use the LLM through the `/api/llm/chat` endpoint, with Ollama auto-discovery.

## Architecture

gazebo-mcp communicates with Gazebo through `gz-transport` topics, with an optional ROS 2 bridge for `apply_control`. Each simulation runs as an isolated subprocess managed by a job scheduler. On Windows, Gazebo is launched via WSL2 with automatic path translation.

```
MCP Client  ──►  gazebo-mcp (FastMCP 3.4)
                        │
              ┌─────────┴──────────┐
              │  Job Scheduler      │
              │  (state machine)    │
              └─────────┬──────────┘
                        │
              ┌─────────▼──────────────┐
              │  Gazebo Server Process │
              │  (gz sim, WSL2/native) │
              └────────────────────────┘

Desktop:  Tauri Shell ──► FastAPI Backend (10991)
                                  │
                          React Frontend (10990)
```

[Architecture deep-dive →](docs/GAZEBO_VS_OTHERS.md)

## Documentation

| Doc | Contents |
|-----|----------|
| `docs/TOOLS.md` | Full reference for all 19 tools with inputs, outputs, examples |
| `docs/CONFIGURATION.md` | All env vars, ports, depot/job paths in one place |
| `docs/DEVELOPMENT.md` | Layout, commands, conventions, version-bump checklist |
| `docs/TROUBLESHOOTING.md` | Gazebo-missing, crash, CORS, /mcp session, shutdown fixes |
| `docs/ONBOARDING.md` | First-timer path: Gazebo/WSL2, Ollama, Docker, first sim |
| `docs/SETUP.md` | Installation, Gazebo version requirements, WSL2 config, troubleshooting |
| `docs/GAZEBO_VS_OTHERS.md` | Comparison with MuJoCo, Isaac Sim, and physics backends |
| `llms.txt` | LLM index for Claude Desktop discovery |
| `llms-full.txt` | Full LLM reference — all tools, env vars, architecture, troubleshooting |
| `PRD.md` | Product requirements document |
| `CHANGELOG.md` | Version history |
| `STATUS.md` | Current compliance and known gaps |
| `TODO.md` | Upcoming work items |

## Ports

| Port | Service |
|------|---------|
| 10991 | FastAPI backend + MCP HTTP + REST API |
| 10990 | Vite React frontend (dev) |
| 11282 | Backend of the installed Windows app |

### Additional Files

| File | Purpose |
|------|---------|
| `.cursorrules` / `.windsurfrules` | Session context injection for Cursor/Windsurf |
| `.claude-plugin/plugin.json` | Claude Code session-start hook |
| `.github/copilot-instructions.md` | GitHub Copilot custom instructions |
| `web_sota/biome.json` | JS/TS linting config (Biome 1.9.4, enforced in CI + pre-commit) |
| `Dockerfile` / `docker-compose.yml` | Containerized deployment |

## Footnotes

[^1]: **Gazebo** — Open-source 3D robotics simulator with physics, sensors, and rendering. [gazebosim.org](https://gazebosim.org)
[^2]: **MCP** — Model Context Protocol. An open standard for AI-agent-to-tool communication.
[^3]: **SDF** — Simulation Description Format. XML-based world and model format used by Gazebo.
