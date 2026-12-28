"""Live MCP smoke test; python examples/check_mcp.py URL [query]."""
# - asyncio: runs the async client session.
# - sys: reads the URL/query CLI arguments.
import asyncio
import sys

# - mcp: official MCP client (ClientSession for the handshake and tool calls).
from mcp import ClientSession
# - mcp.client.streamable_http: context manager for the streamable-http transport.
from mcp.client.streamable_http import streamable_http_client


# Runs a live smoke test against a running MCP server over streamable-http.
async def run():
    """Connect to an MCP server, list tools, and run a search_docs call.

    Reads the server URL and optional query from argv (default "DOCS-DEMO-001"),
    initializes the session, prints server info and tool names, calls search_docs
    with limit 3, and prints the structured content or raises on error. Returns
    nothing; runs under a 60s timeout from the __main__ guard.
    """
    url = sys.argv[1]
    query = sys.argv[2] if len(sys.argv) > 2 else "DOCS-DEMO-001"
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(init.serverInfo)
            tools = await session.list_tools()
            print([t.name for t in tools.tools])
            result = await session.call_tool("search_docs", {"query": query, "limit": 3})
            if result.isError:
                raise RuntimeError(result.content)
            print(result.structuredContent or result.content)


# Script entrypoint: runs the async smoke test under a 60s timeout when executed
# directly (python examples/check_mcp.py URL [query]).
if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(run(), 60))
