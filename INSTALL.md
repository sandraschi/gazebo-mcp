# INSTALL - gazebo-mcp 0.3.0

## Which install do you want?

| Path | You get | Pick when |
|------|---------|-----------|
| **NSIS installer** (`gazebo-mcp-0.3.0-setup.exe`) | Whole product: Tauri desktop app + embedded backend + dashboard | You want to click and go (default for end users) |
| **MCPB bundle** (`gazebo-mcp-0.3.0.mcpb`) | MCP server only, for Claude Desktop | You only need the agent tools, no dashboard |
| **From source** | Everything, editable | You develop or debug the server |

> The `-setup.exe` is **unsigned**: Windows SmartScreen will warn. Click
> **More info → Run anyway**. This is expected for fleet releases (no EV cert).

## 0. Prerequisite: Gazebo itself (all paths)

The server shells out to Gazebo - without it every sim tool reports
`gz_available: false` (the dashboard still works, sims don't).

- **Windows (supported):** install Gazebo Garden/Harmonic inside WSL2 Ubuntu
  (`wsl --install`, then the Gazebo apt repo). Verify:
  `wsl -e bash -lc "gz sim --version"`.
- **Linux:** install Gazebo natively, ensure `gz` is on `PATH`.
- GUI mode (`headless=False`) needs WSLg; headless servers must use `headless=True`.

No Gazebo account, license, or payment. Full walkthrough:
[`docs/ONBOARDING.md`](docs/ONBOARDING.md).

## 1. NSIS installer (default)

1. Download `gazebo-mcp-0.3.0-setup.exe` from the
   [release page](https://github.com/sandraschi/gazebo-mcp/releases/tag/v0.3.0).
2. Run it (SmartScreen → More info → Run anyway), accept the defaults.
3. Launch **Gazebo MCP** from Start. The app spawns its embedded backend on
   port **11282** (dedicated installer port - never the 10991 dev port) and
   opens the dashboard.
4. Sanity: Dashboard hero shows Gazebo status; if `gz_available` is false,
   install Gazebo per §0.

## 2. MCPB bundle (Claude Desktop only)

1. Download `gazebo-mcp-0.3.0.mcpb` from the release page.
2. Claude Desktop → Settings → Extensions → Install from file.
   (This registers the 19 MCP tools; it does **not** install the dashboard -
   use the installer for that.)
3. The bundle runs with the `python` on your PATH (3.11 or newer) and does not
   carry its packages. Install them once:
   `python -m pip install "fastmcp>=3.4.4,<4" "httpx>=0.28" "platformdirs>=4" "prefab-ui>=0.14.0"`

## 3. From source (developers)

```powershell
git clone https://github.com/sandraschi/gazebo-mcp
cd gazebo-mcp
uv sync --group dev
uv run python -m gazebo_mcp   # stdio MCP server
.\start.ps1                    # dashboard :10990 + backend :10991
```

Frontend needs `bun install` in `web_sota/` once (`bun run dev` is started by
`start.ps1`). Backend health: `http://127.0.0.1:10991/health`.

## Claude Desktop stdio config (source installs)

```json
{
  "mcpServers": {
    "gazebo-mcp": {
      "command": "uv",
      "args": ["run", "--project", "C:\\path\\to\\gazebo-mcp", "python", "-m", "gazebo_mcp"],
      "env": { "PYTHONUNBUFFERED": "1" }
    }
  }
}
```

## Ports

| Port | Service |
|------|---------|
| 10991 | Dev backend (source/`start.ps1` only) |
| 10990 | Dev frontend (source/`start.ps1` only) |
| 11282 | **Installer backend** (Tauri sidecar, `GAZEBO_MCP_PORT`) |

## Troubleshooting

- `gz_available: false` → §0 (Gazebo missing); sim tools fail, everything else works.
- Sim exits instantly → `jobs/<id>/runner.log` names the cause (SDF path, GPU/headless, transport clash). Details: [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md).
- Port clash on 10991/10990 → stop the other instance; the installer never touches dev ports.
