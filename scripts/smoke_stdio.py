"""Stdio smoke test for the frozen/source MCP backend (release gate).

Spawns `python -m gazebo_mcp` (or GAZEBO_MCP_EXE when set to the PyInstaller
binary), performs the MCP handshake (`initialize` + `tools/list`), and fails
on ANY non-JSON-RPC stdout line. Run: `uv run python scripts/smoke_stdio.py`.

With a script path as the only argument it runs that entry point instead, from
the script's own folder (mcpb/pack.ps1 uses this on the unpacked bundle).
A server that does not answer within TIMEOUT_S is killed and the smoke fails.
"""

import json
import os
import subprocess
import sys
import threading

TIMEOUT_S = 60
EXE = os.environ.get("GAZEBO_MCP_EXE")
ENTRY = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
# -u (unbuffered): without it the child's small JSON replies sit in the
# stdio buffer and readline() hangs forever (observed 2026-11-04).
if ENTRY:
    CMD = [sys.executable, "-u", ENTRY]
    CWD = os.path.dirname(ENTRY)
else:
    CMD = [EXE] if EXE else [sys.executable, "-u", "-m", "gazebo_mcp"]
    CWD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rpc(proc: subprocess.Popen, msg: dict) -> dict:
    proc.stdin.write((json.dumps(msg) + "\n").encode())
    proc.stdin.flush()
    line = proc.stdout.readline().decode().strip()
    return json.loads(line)


def notify(proc: subprocess.Popen, msg: dict) -> None:
    # Notifications carry no id and get no reply - write only, never read.
    proc.stdin.write((json.dumps(msg) + "\n").encode())
    proc.stdin.flush()


def main() -> int:
    proc = subprocess.Popen(
        CMD,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=CWD,
    )
    assert proc.stdin and proc.stdout
    # readline() has no timeout: kill a silent server so the read returns.
    watchdog = threading.Timer(TIMEOUT_S, proc.kill)
    watchdog.daemon = True
    watchdog.start()
    try:
        init = rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "smoke", "version": "0.0.0"},
                },
            },
        )
        assert init.get("result", {}).get("serverInfo", {}).get("name"), (
            f"bad initialize: {init}"
        )
        notify(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools = rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in tools.get("result", {}).get("tools", [])]
        assert len(names) >= 19, f"expected >=19 tools, got {len(names)}: {names}"
        print(f"stdio smoke OK: {len(names)} tools via {' '.join(CMD)}")
        return 0
    except Exception as e:  # noqa: BLE001 - smoke script, report and exit nonzero
        print(f"stdio smoke FAILED: {e}")
        return 1
    finally:
        watchdog.cancel()
        try:
            proc.kill()
        except Exception:  # noqa: BLE001, S110 - best-effort cleanup
            pass


if __name__ == "__main__":
    sys.exit(main())
