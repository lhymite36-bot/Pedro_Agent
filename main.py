"""Run Pedro_Agent.

    python main.py
    python main.py --init
    python main.py --voice
    python main.py --mcp     (1.9.7: local MCP server for Freebuff Desktop, stdio)
"""

import sys

# pythonw / redirected logs on Windows default to cp1252: never crash on emoji or \ufeff.
for _s in (sys.stdout, sys.stderr):
    try:
        if _s is not None:
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    import crash_reports

    crash_reports.install()
except Exception:
    pass

if "--mcp" in sys.argv[1:]:
    # 1.9.7: Freebuff MCP bridge. Started before agent_core so nothing prints to stdout.
    from pedbot_mcp import main as _mcp_main

    raise SystemExit(_mcp_main())

from agent_core import main

if __name__ == "__main__":
    raise SystemExit(main())
