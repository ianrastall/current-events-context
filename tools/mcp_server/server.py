"""MCP (stdio) server over the current-events distribution data.

    pip install -r tools/mcp_server/requirements.txt
    python tools/mcp_server/server.py
"""
from __future__ import annotations

import datetime as dt

from mcp.server import MCPServer

from store import Store

mcp = MCPServer("current-events")
store = Store()


@mcp.tool()
def recent_events(days: int = 7) -> str:
    """World events for the most recent `days` days of coverage (1-31)."""
    last = store.latest_date()
    first = last - dt.timedelta(days=max(1, min(days, 31)) - 1)
    return store.range_text(first.isoformat(), last.isoformat())


@mcp.tool()
def get_day(date: str) -> str:
    """World events for one day, given as YYYY-MM-DD (coverage starts 2009)."""
    return store.range_text(date, date)


@mcp.tool()
def get_range(start: str, end: str) -> str:
    """World events from start to end (YYYY-MM-DD), at most 31 days."""
    return store.range_text(start, end)


@mcp.tool()
def search_events(query: str, start: str = "", end: str = "", limit: int = 50) -> str:
    """Full-text search of events; all words must match. Newest first."""
    return store.search(query, start or None, end or None, limit)


if __name__ == "__main__":
    mcp.run()
