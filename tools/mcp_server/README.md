# current-events MCP server

Gives Claude and other MCP clients direct access to the distributed events:
`recent_events`, `get_day`, `get_range` and `search_events`.

On first use it downloads `events.sqlite` from the `consumer-latest` release,
verifies its checksum and caches it under `~/.cache/current-events-context`
(override with `CURRENT_EVENTS_CACHE`). Newer days come from the public site.
Search covers only the downloaded bundle.

```powershell
pip install -r tools/mcp_server/requirements.txt
```

Claude Code:

```powershell
claude mcp add current-events -- python D:/path/to/tools/mcp_server/server.py
```

Claude Desktop (`claude_desktop_config.json`):

```json
{"mcpServers": {"current-events": {"command": "python", "args": ["D:/path/to/tools/mcp_server/server.py"]}}}
```
