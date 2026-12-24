# BUILD_LOG - gazebo-mcp

Running record for NSIS/installer builds (fleet NSIS build gate: create this
file if missing, document every build failure + fix).

## 0.3.0 RC - 2026-11-04 (pre-release prep, no installer built yet)

- Prep only: version sync 0.3.0 (7 places), operator port 11282 (corrected 2026-12-23: this line first said 11176 and the code 11259, both owned by other repos), INSTALL.md,
  smoke_stdio.py, mcpb pack. No `native/build.ps1` run in this pass.
- Known blockers for the Class A release: no CUA smoke test
  (`scripts/cua-smoke.py` + `cua-nsis-config.json` + `just cua-nsis-test`
  all missing; pywinauto not installed).

## 0.3.0 - 2026-12-24 (installer build, released)

- Command: `just build-native`, `just mcpb-pack`, `just cua-nsis-test`
- Result: the first trial build passed (NSIS 35.7 MB, `.mcpb` 34 KB) and so did its smoke test, 12 of 12 phases.
  Looking at the screenshots and using the installed app still found problems, fixed before the final build:
  - Skills page empty in the installed app: repo-relative path. Now read from the package; the build checks `/api/skills`.
  - Demos page stuck on "Loading...": `async` health routes ran `gz` and blocked all requests. Now plain functions.
  - Closing the app would leave the onefile backend running: `child.kill()` ends only the bootloader. Now `taskkill /T`.
  - `mcpb/pack.ps1`: PS 5.1 returned an empty exit code (handle never read) and the launch check imported the dev
    install instead of the bundle; `server.py` did nothing when run directly.
  - The build smoke used fixed port 11999 and left its server running; now a free port, whole tree ended, plus a stdio handshake.
- The next build was blocked by the release gate: its smoke test failed page navigation three times because the app
  opened a terminal window for every `wsl gz` call and lost the focus. A backend built with `console=False` needs
  `CREATE_NO_WINDOW` on every child process; the desktop shell needs it for its `powershell.exe` helpers too.
  Three Gazebo checks opened 12 windows before the fix and none after.
- Checked by hand on the trial installer: slalom demo in Gazebo 10.1.0 (rover and 5 cones spawned); backend listens on
  127.0.0.1 only; after closing the window no backend and no `gz` process is left; uninstall removes the folder.
- The `.mcpb` was also started from a clean Python 3.12 with only the packages INSTALL.md lists: 19 tools, `sim_status` answers.
- CUA: `cua-reports/cua-result.json` (not committed) is bound to the shipped installer by SHA-256 and checked by
  `check-release-gate.ps1`.

## Template for future builds

```
## X.Y.Z - YYYY-MM-DD (installer build)
- Command: powershell -File native/build.ps1
- Result: ok / FAILED at step N (...)
- Fixes applied: ...
- CUA: cua-reports/cua-result.json all_passed=... installer_sha256=...
- Gate: check-release-gate.ps1 -Local → ...
```
