#!/usr/bin/env python3
"""Small, read-only demonstration client for the mdocs MCP server."""
from __future__ import annotations

# - argparse: CLI argument/parsing for address, port, filters.
# - asyncio: async client sessions and to_thread input.
# - ipaddress: validates IPv4/IPv6 addresses.
# - json: parses text-returning MCP payloads.
# - re: strips terminal-control characters from output.
# - shlex: splits command lines.
# - sys: exit codes and stderr.
# - datetime.timedelta: MCP read timeout.
# - urllib.parse: URL split/normalize.
import argparse
import asyncio
import ipaddress
import json
import re
import shlex
import sys
from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit

# - mcp: official MCP client (ClientSession for handshake and tool calls).
from mcp import ClientSession
# - mcp.client.streamable_http: context manager for the streamable-http transport.
from mcp.client.streamable_http import streamable_http_client

# Default MCP host for local servers.
DEFAULT_HOST = "127.0.0.1"
# Default MCP port for local servers.
DEFAULT_PORT = 8080
# Supported search modes.
MODES = ("auto", "keyword", "hybrid")
# Interactive command reference printed at startup.
COMMANDS = """Commands:
  /sources                     List all source/version pairs
  /source NAME                 Set source filter (use * to clear)
  /version LABEL               Set version filter (use * to clear; "" for empty)
  /mode auto|keyword|hybrid    Set search mode
  /limit N                     Set result limit (1-100)
  /get ID [OFFSET [CHAR]]      Read a document revision (20 chunks per page)
  /history ID [OFFSET]         List document revisions
  /help                        Show commands
  /quit                        Exit
Anything else is a search query."""


# Builds a full MCP endpoint URL from a bare address, adding the /mcp path when needed.
def endpoint_url(address: str, port: int | None = None) -> str:
    """Accept hostname, IP, host:port or an explicit HTTP(S) URL."""
    address = address.strip()
    if not address or any(c.isspace() for c in address):
        raise ValueError("Invalid server address")
    explicit = "://" in address
    if not explicit:
        try:
            if ipaddress.ip_address(address).version == 6:
                address = f"[{address}]"
        except ValueError:
            pass
    parsed = urlsplit(address if explicit else "http://" + address)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Use a hostname, IP, IP:port or HTTP(S) URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Credentials in the URL are not supported")
    if parsed.fragment:
        raise ValueError("URL fragments are not supported")
    if not explicit and (parsed.path not in ("", "/") or parsed.query):
        raise ValueError("Use a full HTTP(S) URL to specify a custom path")
    existing = parsed.port
    if port is not None and existing is not None and port != existing:
        raise ValueError("Conflicting port numbers")
    selected = port if port is not None else existing
    if selected is None and not explicit:
        selected = DEFAULT_PORT
    if selected is not None and not 1 <= selected <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    netloc = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    if selected is not None:
        netloc += f":{selected}"
    return urlunsplit((parsed.scheme, netloc, parsed.path if parsed.path not in ("", "/")
                       else "/mcp", parsed.query, ""))


# Strips non-printable/terminal-control characters from remote text before display.
def printable(value) -> str:
    """Treat remote document text as data, not terminal control commands."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", str(value))


# Validates and converts a string argument to an int within optional bounds.
def number(value: str, minimum: int, maximum: int | None = None) -> int:
    """Validate and convert a string argument to an int within bounds.

    Raises ValueError when the value is below minimum or above maximum (open upper
    bound when maximum is None). Returns the int value.
    """
    result = int(value)
    if result < minimum or (maximum is not None and result > maximum):
        raise ValueError(f"Value must be >= {minimum}" +
                         (f" and <= {maximum}" if maximum is not None else ""))
    return result


# Calls an MCP tool and returns its JSON object, raising on error or non-JSON output.
async def call(session: ClientSession, name: str, args: dict) -> dict:
    """Invoke a read-only MCP tool and return its JSON object payload.

    Raises RuntimeError on tool error; returns structuredContent, or falls back to
    parsing a text JSON item. Returns a dict.
    """
    response = await session.call_tool(name, args)
    if response.isError:
        message = " ".join(getattr(item, "text", "") for item in response.content)
        raise RuntimeError(message or f"{name} returned an error")
    if isinstance(response.structuredContent, dict):
        return response.structuredContent
    # Compatibility with MCP servers that return JSON as text.
    for item in response.content:
        if getattr(item, "type", None) == "text":
            try:
                payload = json.loads(item.text)
            except ValueError:
                continue
            if isinstance(payload, dict):
                return payload
    raise RuntimeError(f"{name} did not return a JSON object")


# Paginates and prints all indexed source/version namespaces.
async def list_sources(session: ClientSession) -> None:
    """List indexed source/version pairs, paginating until exhausted.

    Prints each source with version and document count, validating next_offset to
    avoid loops. Returns nothing.
    """
    print("\nNamespaces:")
    offset = 0
    count = 0
    while True:
        page = await call(session, "list_sources", {"offset": offset, "limit": 30})
        for item in page["sources"]:
            version = item["version"] or "(empty)"
            print(printable(f"  {item['source']} | version: {version} | "
                            f"documents: {item['documents']}"))
            count += 1
        next_offset = page.get("next_offset")
        if next_offset is None:
            break
        if not isinstance(next_offset, int) or next_offset <= offset:
            raise RuntimeError("Cannot continue source listing: invalid next_offset")
        offset = next_offset
    if not count:
        print("  No indexed sources.")
    print()


# Runs a search_docs call and prints formatted results with citations.
async def search(session: ClientSession, query: str, options: dict) -> None:
    """Execute a search and print each result with its citation fields.

    Builds args from the query and non-None options, prints returned count, per-result
    title/source/version/id/heading/uri/method/score/snippet, and a truncation warning
    when the server truncated output. Returns nothing.
    """
    args = {"query": query, **{k: v for k, v in options.items() if v is not None}}
    data = await call(session, "search_docs", args)
    print(f"\nFound {data['returned']} returned result(s).")
    for pos, item in enumerate(data["results"], start=1):
        print(printable(f"\n[{pos}] {item['title']}"))
        print(printable(f"    Source: {item['source']} | Version: {item['version'] or '(empty)'}"))
        print(printable(f"    Document ID: {item['doc_id']} | Revision: {item['revision']} | "
                        f"Chunk: {item['ordinal']} (ID {item['chunk_id']})"))
        if item.get("heading"):
            print(printable(f"    Heading: {item['heading']}"))
        print(printable(f"    URI: {item['uri']}"))
        print(printable(f"    Method: {item['method']} | Score: {item['score']}"))
        print()
        print(printable(item["snippet"]))
    if data.get("truncated"):
        print("\nWarning: server output was truncated by its output budget.")
    print()


# Handles /get: reads a document revision and prints its chunks with pagination hints.
async def get_document(session: ClientSession, args: list[str]) -> None:
    """Print one document revision and its chunks from /get ID [OFFSET [CHAR]].

    Validates 1-3 args, fetches the revision, prints metadata/chunks, and suggests a
    continue command when truncated. Returns nothing.
    """
    if not 1 <= len(args) <= 3:
        raise ValueError("Usage: /get ID [OFFSET [CHAR]]")
    doc_id = number(args[0], 1)
    offset = number(args[1], 0) if len(args) >= 2 else 0
    char_offset = number(args[2], 0) if len(args) >= 3 else 0
    data = await call(session, "get_document", {"doc_id": doc_id, "offset": offset,
                                               "char_offset": char_offset, "max_chunks": 20})
    doc = data["document"]
    print(printable(f"\n{doc['title']} | ID: {doc['id']} | Revision: {doc['revision']} | "
                    f"Active: {doc['active']} | Source: {doc['source']} | Version: {doc['version']}"))
    print(printable(doc["uri"]))
    for chunk in data["chunks"]:
        print(printable(f"\nChunk {chunk['ordinal']} | {chunk['heading']}"))
        print(printable(chunk["text"]))
    if data.get("truncated"):
        next_offset = data.get("next_offset")
        if next_offset is not None:
            print(f"\nContinue with /get {doc_id} {next_offset} {data.get('next_char_offset', 0)}")
        else:
            print("\nWarning: result truncated.")
    print()


# Handles /history: lists document revisions with pagination hints.
async def history(session: ClientSession, args: list[str]) -> None:
    """List document revisions from /history ID [OFFSET] with a continue hint.

    Validates 1-2 args, fetches revisions, prints each with active/fetched time, and
    suggests continuing when more revisions exist. Returns nothing.
    """
    if not 1 <= len(args) <= 2:
        raise ValueError("Usage: /history ID [OFFSET]")
    doc_id = number(args[0], 1)
    offset = number(args[1], 0) if len(args) > 1 else 0
    data = await call(session, "document_history", {"doc_id": doc_id, "offset": offset})
    print(f"\nHistory for document {doc_id}:")
    for rev in data["revisions"]:
        print(printable(f"  ID {rev['id']} | revision {rev['revision']} | "
                        f"active: {rev['active']} | fetched: {rev['fetched_at']}"))
    if data.get("next_offset") is not None:
        print(f"Continue with /history {doc_id} {data['next_offset']}")
    print()


# Drives the interactive REPL: lists sources, prints commands, and dispatches input.
async def interactive(session: ClientSession, options: dict) -> None:
    """Run the interactive search REPL until EOF or /quit.

    Lists namespaces, prints COMMANDS and current filters, then loops reading input:
    non-slash lines are searches; slash lines dispatch /sources /get /history /mode
    /limit /source /version /help /quit. Returns nothing.
    """
    await list_sources(session)
    print(COMMANDS)
    print("\nFilters: " + printable(options))
    while True:
        try:
            line = (await asyncio.to_thread(input, "Query> ")).strip()
        except EOFError:
            break
        if not line:
            continue
        try:
            if not line.startswith("/"):
                await search(session, line, options)
                continue
            command, *args = shlex.split(line)
            if command in ("/quit", "/exit"):
                break
            if command == "/help":
                print(COMMANDS)
            elif command == "/sources":
                await list_sources(session)
            elif command == "/get":
                await get_document(session, args)
            elif command == "/history":
                await history(session, args)
            elif command in ("/source", "/version", "/mode", "/limit"):
                if len(args) != 1:
                    raise ValueError(f"Usage: {command} VALUE")
                field = command[1:]
                value = args[0]
                if field == "limit":
                    value = number(value, 1, 100)
                elif field == "mode" and value not in MODES:
                    raise ValueError("Choose auto, keyword or hybrid")
                elif field in ("source", "version") and value == "*":
                    value = None
                options[field] = value
                print("Filters: " + printable(options))
            else:
                print("Unknown command. Use /help.")
        except (ValueError, RuntimeError) as exc:
            print("Error: " + printable(exc), file=sys.stderr)


# Connects to an MCP server over streamable-http and runs search or the interactive REPL.
async def run(url: str, args: argparse.Namespace) -> None:
    """Connect, initialize, then search once or enter interactive mode.

    Builds filter options, opens the streamable-http session, prints connected tools,
    and either runs a single query (--query) or the interactive REPL. Returns nothing.
    """
    options = dict(source=args.source, version=args.version, mode=args.mode, limit=args.limit)
    print(f"Connecting to {printable(url)}")
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=args.timeout)) as session:
            init = await session.initialize()
            tools = await session.list_tools()
            print(printable(f"Connected to {init.serverInfo.name}. Available tools: "
                            + ", ".join(t.name for t in tools.tools)))
            if args.query is not None:
                await search(session, args.query, options)
            else:
                await interactive(session, options)


# CLI entrypoint: parses args, validates the endpoint, and runs the client.
def main() -> int:
    """Parse CLI arguments, validate inputs, and run the client returning an exit code.

    Builds the argparse parser with address/port/filters, validates the endpoint and
    timeout, runs the client, and maps KeyboardInterrupt/exceptions to exit codes
    (0 success, 130 interrupted, 1 error). Returns an int exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="Examples: 127.0.0.1 8080, localhost:8080, "
                                            "https://example.com/mcp")
    parser.add_argument("address", nargs="?", default=DEFAULT_HOST,
                        help="Server IP, hostname, host:port or full HTTP(S) URL")
    parser.add_argument("port", nargs="?", type=int, help="Optional separate port")
    parser.add_argument("--source", help="Initial source filter")
    parser.add_argument("--version", help="Initial version filter")
    parser.add_argument("--mode", choices=MODES, default="auto")
    parser.add_argument("--limit", type=int, choices=range(1, 101), default=5,
                        metavar="1-100")
    parser.add_argument("--timeout", type=int, default=60, help="MCP response timeout (seconds)")
    parser.add_argument("--query", help="Perform a single search and exit")
    args = parser.parse_args()
    try:
        url = endpoint_url(args.address, args.port)
        number(str(args.timeout), 1)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        asyncio.run(run(url, args))
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
    except Exception as exc:
        print("Connection or MCP error: " + printable(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
