"""PyInstaller entry point — dual transport (stdio or HTTP)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
# Frozen builds: load these before any tool code (TAURI_PRODUCTION_PITFALLS E).
import _datetime  # noqa: F401, E402
import _strptime  # noqa: F401, E402

import mcp.types  # noqa: F401, E402

port = os.environ.get("GAZEBO_MCP_PORT") or os.environ.get("MCP_PORT")
if port:
    host = os.environ.get("GAZEBO_MCP_HOST", "127.0.0.1")
    import uvicorn

    from web_sota.backend.server import app

    uvicorn.run(app, host=host, port=int(port), log_level="info")
else:
    from gazebo_mcp.server import main

    main()
