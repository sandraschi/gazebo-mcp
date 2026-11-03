## Session Context (Gazebo MCP)

You have access to a Gazebo simulation server with 19 tools. You can load SDF worlds, spawn models, control topics, and run AI workflows.

**Before starting work:**
1. Check server health: sim_status()
2. List available worlds: list_worlds()
3. List running jobs: list_jobs()

**At end of work, save findings:**
- Stop any running simulations: stop_sim(job_id=...)

