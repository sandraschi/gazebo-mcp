# BUILD_LOG - gazebo-mcp

Running record for NSIS/installer builds (fleet NSIS build gate: create this
file if missing, document every build failure + fix).

## 0.3.0 RC - 2026-11-04 (pre-release prep, no installer built yet)

- Prep only: version sync 0.3.0 (7 places), operator port 11282 (corrected 2026-12-23: this line first said 11176 and the code 11259, both owned by other repos), INSTALL.md,
  smoke_stdio.py, mcpb pack. No `native/build.ps1` run in this pass.
- Known blockers for the Class A release: no CUA smoke test
  (`scripts/cua-smoke.py` + `cua-nsis-config.json` + `just cua-nsis-test`
  all missing; pywinauto not installed).

## Template for future builds

```
## X.Y.Z - YYYY-MM-DD (installer build)
- Command: powershell -File native/build.ps1
- Result: ok / FAILED at step N (...)
- Fixes applied: ...
- CUA: cua-reports/cua-result.json all_passed=... installer_sha256=...
- Gate: check-release-gate.ps1 -Local → ...
```
