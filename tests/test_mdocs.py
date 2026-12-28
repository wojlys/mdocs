# - asyncio: runs async MCP client sessions.
# - io: BytesIO in-memory buffers for archives.
# - json: mock HTTP request/response payloads.
# - os: env vars and proxy handling.
# - socket: bind loopback ports for MCP transports.
# - subprocess, sys: run the CLI and mock server as processes.
# - threading, time: run and poll the mock HTTP server.
# - zipfile, zlib: build and compress test archives.
# - http.server: loopback HTTP server for ingest/retrieval tests.
import asyncio
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# - pytest: test runner and fixtures.
import pytest

from mdocs.chunking import split_text
from mdocs.config import Settings, Source, load_settings
from mdocs.db import backup, connect, rebuild, stats
from mdocs.ingest import archive_entries, index_source, inventory
from mdocs.retrieval import backfill, get_document, search, search_payload, size


# Forces the loopback mock server to bypass any corporate proxy for all tests.
@pytest.fixture(autouse=True)
def local_test_network(monkeypatch):
    """Isolate tests from proxies by adding loopback addresses to NO_PROXY.

    Monkeypatches NO_PROXY/no_proxy to include 127.0.0.1 and localhost. Autouse,
    so every test gets loopback-only routing. Returns nothing.
    """
    # The test HTTP fixture is loopback-only even when a corporate proxy is set.
    for key in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(key, os.environ.get(key, "") + ",127.0.0.1,localhost")


# Base test Settings: an in-temp-dir DB and small chunk size.
@pytest.fixture
def cfg(tmp_path):
    """Provide default test Settings over a temp-dir DB with small chunks.

    Returns a Settings instance with db_path under tmp_path and chunk_chars=256.
    """
    return Settings(db_path=tmp_path / "db.sqlite3", chunk_chars=256)


# Provides a local Source with two small documents under a temp dir.
@pytest.fixture
def local(tmp_path):
    """Provide a local Source pointing at a temp dir with guide.md and other.txt.

    Returns a Source(name="test", version="1.0") for indexing tests.
    """
    root = tmp_path / "docs"
    root.mkdir()
    (root / "guide.md").write_text("# Networking\n## Firewall\nUse ingress allow rules for TCP.\n",
                                   encoding="utf-8")
    (root / "other.txt").write_text("Storage uses redundant mirrors.", encoding="utf-8")
    return Source(name="test", location=str(root), version="1.0")


# Verifies config precedence: CLI override > env > file.
def test_config(tmp_path, monkeypatch):
    """Assert Settings precedence is CLI override, then env, then TOML file.

    Writes a TOML tika_url and max_output_tokens, sets MDOCS_TIKA_URL via env, and
    overrides tika_url via call args; asserts the final values win per layer.
    """
    file = tmp_path / "config.toml"
    file.write_text('tika_url="http://file/tika"\nmax_output_tokens=5000\n')
    monkeypatch.setenv("MDOCS_TIKA_URL", "http://env/tika")
    cfg = load_settings(file, {"tika_url": "http://parameter/tika"})
    assert cfg.tika_url == "http://parameter/tika"
    assert cfg.max_output_tokens == 5000
    assert load_settings(file).tika_url == "http://env/tika"


# Checks heading-aware Markdown chunking respects size and fenced code.
def test_chunking():
    """Assert split_text respects max_chars, preserves headings, and skips fenced code.

    Feeds nested headings plus a fenced block containing a fake heading and asserts
    chunk sizes, heading prefixes, and that the fenced text is not treated as a heading.
    """
    text = "# A\n## B\n```\n# not heading\n```\n" + "long " * 400
    chunks = split_text(text, 256, True)
    assert all(len(s) <= 256 for _, s in chunks)
    assert "A / B" in [h for h, _ in chunks]
    assert all("not heading" not in h for h, _ in chunks)


# Exercises the full index/search/backup lifecycle and revision handling.
def test_lifecycle(cfg, local, tmp_path):
    """Drive indexing, search, revisions, rebuild, and backup end-to-end.

    Indexes local docs, asserts added/unchanged counts and headings, mutates files
    to test updates/removals and revision bumping, rebuilds FTS, and verifies a DB
    backup matches the source.
    """
    assert index_source(cfg, local).added == 2
    assert index_source(cfg, local, True).unchanged == 2
    first = search(cfg, "firewall", source="test", version="1.0")[0]
    assert first.heading == "Networking / Firewall"
    with connect(cfg.db_path) as c:
        assert c.execute("SELECT version FROM schema_version").fetchone()[0] == 1
        c.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('integrity-check')")
    from pathlib import Path
    p = Path(local.location)
    (p / "guide.md").write_text("# Router\nIPv6 routing and forwarding", encoding="utf-8")
    (p / "other.txt").unlink()
    report = index_source(cfg, local, True)
    assert (report.updated, report.removed) == (1, 1)
    assert not search(cfg, "firewall")
    assert search(cfg, "IPv6")[0].revision == 2
    assert get_document(cfg, first.doc_id)["document"]["active"] == 0
    rebuild(cfg.db_path)
    assert search(cfg, "routing")
    dest = tmp_path / "backup.sqlite3"
    backup(cfg.db_path, dest)
    assert stats(dest) == stats(cfg.db_path)


# Verifies search output is trimmed to a byte budget without losing citations.
def test_output_budget(cfg, local):
    """Assert search_payload respects the byte budget and validates query limits.

    Indexes docs, asserts a 512-byte payload fits, and that empty/invalid queries
    (search for a missing word, a quoted-empty query) and a bad doc id raise.
    """
    index_source(cfg, local)
    result = search_payload(search(cfg, "firewall"), 512)
    assert size(result) <= 512
    assert not search(cfg, "nonexistentword")
    with pytest.raises(ValueError):
        search(cfg, '""')
    with pytest.raises(ValueError):
        get_document(cfg, 9999)


# Verifies get_document chunk pagination reconstructs the full text.
def test_pagination(cfg, tmp_path):
    """Assert chunked get_document reads fully via next_offset/next_char_offset.

    Indexes a large file, requests it in 512-byte chunks, and loops pagination
    until complete, asserting the concatenation equals the original text.
    """
    p = tmp_path / "large.txt"
    p.write_text("abcdefghijk " * 250)
    cfg = cfg.model_copy(update={"chunk_chars": 3600})
    index_source(cfg, Source(name="long", location=str(p)))
    hit = search(cfg, "abcdefghijk")[0]
    doc = get_document(cfg, hit.doc_id, budget=512)
    assert size(doc) <= 512 and doc["truncated"]
    chunks = []
    while True:
        chunks.extend(c["text"] for c in doc["chunks"])
        if not doc["truncated"]:
            break
        doc = get_document(cfg, hit.doc_id, doc["next_offset"], doc["next_char_offset"], budget=512)
    assert "".join(chunks) == p.read_text().strip()


# Verifies zip ingestion and path-escape rejection.
def test_archive(cfg, tmp_path):
    """Assert supported files inside a zip are indexed and .. escapes are rejected.

    Writes a readme.md into a zip and asserts it is indexed; then asserts an
    archive with ../escape.txt raises ValueError via archive_entries.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("a/readme.md", "# Archive\nAn indexed artifact")
    p = tmp_path / "docs.zip"
    p.write_bytes(buf.getvalue())
    assert index_source(cfg, Source(name="zip", location=str(p))).added == 1
    assert search(cfg, "artifact")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("../escape.txt", "no")
    with pytest.raises(ValueError):
        list(archive_entries(buf.getvalue(), "bad.zip", cfg))


# Confirms a failed sync keeps prior documents rather than invalidating the index.
def test_sync_failure_keeps_previous(cfg, tmp_path, local):
    """Assert a partial/failed scan does not deactivate previously indexed docs.

    Indexes local docs, deletes a file and adds an unreadable one, then asserts the
    run reports errors but removes nothing and the earlier content is still searchable.
    """
    from pathlib import Path
    index_source(cfg, local)
    (Path(local.location) / "other.txt").unlink()
    (Path(local.location) / "broken.txt").write_bytes(b"\xff")
    report = index_source(cfg, local, True)
    assert report.errors and report.removed == 0
    assert search(cfg, "storage")


# Builds a minimal compressed Sphinx inventory v2 for ingest tests.
def packed_inventory():
    """Construct a zlib-compressed Sphinx inventory v2 with one object entry.

    Returns bytes parseable by ingest.inventory, containing a demo.py:function entry.
    """
    return (b"# Sphinx inventory version 2\n# Project: Demo\n# Version: 1.0\n"
            b"# The remainder of this file is compressed using zlib.\n"
            + zlib.compress(b"demo.connect py:function 1 api.html#$ -\n"))


# Spins up a loopback HTTP server mocking docs, objects.inv, Tika PUT, and LLM APIs.
@pytest.fixture
def remote():
    """Yield a loopback base URL for a mock HTTP server covering ingest and LLM calls.

    The nested Handler serves HTML docs, a Sphinx objects.inv, a Tika PUT endpoint,
    and /v1/embeddings + /rerank. Returns a generator yielding the base URL.
    """
    # In-test HTTP handler: serves docs, inventory, Tika, and LLM endpoints.
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, payload, content_type="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path == "/docs/":
                self.send(b'<html><title>Demo</title><body><main><h1>Overview</h1>'
                          b'<p>A documentation example.</p><a href="api.html">API</a>'
                          b'<a href="/private">outside</a></main></body></html>', "text/html")
            elif self.path == "/docs/objects.inv":
                self.send(packed_inventory(), "application/octet-stream")
            elif self.path == "/docs/api.html":
                self.send(b'<html><title>API</title><body><main><dl><dt id="demo.connect">'
                          b'demo.connect()</dt><dd>Establish a durable socket connection.</dd>'
                          b'</dl></main></body></html>', "text/html")
            else:
                self.send(b"private", "text/plain", 404)

        def do_PUT(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send(b"Extracted PDF documentation for TLS certificates.", "text/plain")

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/v1/embeddings":
                # Scores mirror/redundancy inputs higher so rerank ordering is deterministic.
                def vector(text):
                    return [1.0, 0.1] if ("mirror" in text.lower() or "redundancy" in text.lower()) else [0.1, 1.0]
                self.send(json.dumps({"data": [{"index": i, "embedding": vector(t)}
                                              for i, t in enumerate(req["input"])]}).encode())
            elif self.path == "/rerank":
                self.send(json.dumps({"results": [{"index": i, "relevance_score": 1 / (i + 1)}
                                                 for i in range(len(req["documents"]))]}).encode())
            else:
                self.send(b"{}", status=503)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


# Verifies remote Sphinx ingestion, scoping, and Tika PDF extraction.
def test_remote_ingestion(cfg, remote, tmp_path):
    """Assert Sphinx inventory indexing, scope limits, and Tika extraction work.

    Indexes a sphinx source via the mock server, checks object URIs are scoped (no
    /private), and asserts a placeholder PDF is extracted via Tika to searchable text.
    """
    assert list(inventory(packed_inventory(), 10000))[0][4] == "api.html#demo.connect"
    report = index_source(cfg, Source(name="remote", location=remote + "/docs/", kind="sphinx"))
    assert report.added == 3 and not report.errors
    hits = search(cfg, "demo.connect", source="remote")
    assert any("api.html#demo.connect" in h.uri for h in hits)
    assert all(not h.uri.endswith("/private") for h in search(cfg, "private"))
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.7 placeholder")
    cfg = cfg.model_copy(update={"tika_url": remote + "/tika"})
    assert index_source(cfg, Source(name="pdf", location=str(pdf))).added == 1
    assert search(cfg, "certificates")


# Verifies hybrid (RRF + rerank) fusion and graceful fallback to BM25.
def test_hybrid(cfg, remote, local):
    """Assert semantic fusion reranks correctly and falls back to BM25 on failure.

    Enables semantic+rerank, asserts the hybrid method label and result ordering,
    then points endpoints at a failing server and asserts BM25 fallback.
    """
    cfg = cfg.model_copy(update={"embedding_url": remote + "/v1/embeddings",
                                 "rerank_url": remote + "/rerank", "semantic": True, "rerank": True})
    index_source(cfg, local)
    assert backfill(cfg) > 0
    assert backfill(cfg) == 0
    results = search(cfg, "redundancy")
    assert results and "rrf+rerank" == results[0].method
    assert "other.txt" in results[0].uri
    broken = cfg.model_copy(update={"embedding_url": remote + "/fail", "rerank_url": remote + "/fail"})
    assert search(broken, "firewall")[0].method == "bm25"


# Runs the CLI as a subprocess to verify exit codes and commands end-to-end.
def test_cli(cfg, local, monkeypatch):
    """Drive the CLI via subprocess and assert command exit codes.

    Sets MDOCS_DB_PATH/MDOCS_CONFIG env, runs --version/config/index/search, and
    asserts 0 for success, 3 for no matches, and 1 for an invalid query.
    """
    env = {**os.environ, "MDOCS_DB_PATH": str(cfg.db_path), "MDOCS_CONFIG": str(cfg.db_path.parent / "conf")}
    # Runs the mdocs CLI as a subprocess and returns the completed process.
    def run(*args):
        return subprocess.run([sys.executable, "-m", "mdocs", *args],
                              env=env, capture_output=True, text=True, timeout=30)
    assert run("--version").stdout.strip() == "0.1.0"
    assert run("config", "init").returncode == 0
    assert run("config", "show").returncode == 0
    assert run("index", local.location, "--source", local.name).returncode == 0
    assert run("search", "firewall").returncode == 0
    assert run("search", "nonexistentword").returncode == 3
    assert run("search", '""').returncode == 1


# Asserts a live MCP client session behaves correctly across all four tools.
async def validate_session(session):
    """Exercise the MCP tools over a client session and assert responses.

    Verifies server name, tool list, search/get/list/document_history results, and
    that bad args (oversized query, disallowed endpoint, missing doc) error out.
    """
    init = await session.initialize()
    assert init.serverInfo.name == "mdocs"
    tools = await session.list_tools()
    assert {t.name for t in tools.tools} == {"search_docs", "get_document", "list_sources", "document_history"}
    tool = next(t for t in tools.tools if t.name == "search_docs")
    assert tool.inputSchema["properties"]["limit"]["maximum"] == 100
    result = await session.call_tool("search_docs", {"query": "firewall"})
    assert not result.isError
    doc_id = result.structuredContent["results"][0]["doc_id"]
    result = await session.call_tool("get_document", {"doc_id": doc_id})
    assert not result.isError and result.structuredContent["chunks"]
    assert (await session.call_tool("get_document", {"doc_id": 999999})).isError
    assert (await session.call_tool("search_docs", {"query": "x", "limit": 999})).isError
    assert (await session.call_tool("search_docs", {"query": "x",
             "embedding_endpoint": "http://evil.invalid"})).isError
    assert not (await session.call_tool("document_history", {"doc_id": doc_id})).isError
    assert not (await session.call_tool("list_sources", {})).isError


# Validates the MCP server over a stdio client transport.
def test_stdio(cfg, local):
    """Connect an MCP client over stdio and run the shared session validation.

    Starts the mdocs serve --stdio server and asserts validate_session passes over
    the stdio transport.
    """
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    index_source(cfg, local)
    # Runs the MCP stdio server and validates a client session.
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "mdocs", "serve"],
                                      env={**os.environ, "MDOCS_DB_PATH": str(cfg.db_path)})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await validate_session(session)
    asyncio.run(asyncio.wait_for(run(), 30))


# Validates the MCP server over a streamable-http client transport.
def test_streamable_http(cfg, local):
    """Start a streamable-http server and validate a client session over HTTP.

    Binds a loopback port, starts mdocs serve --streamable-http, polls until ready,
    runs validate_session, then terminates the server.
    """
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    index_source(cfg, local)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen([sys.executable, "-m", "mdocs", "serve", "--transport",
                                "streamable-http", "--port", str(port)],
                               env={**os.environ, "MDOCS_DB_PATH": str(cfg.db_path)},
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.1):
                    break
            except OSError:
                time.sleep(.05)
        else:
            raise RuntimeError("HTTP MCP server failed to start")
        # Runs the MCP streamable-http client and validates a session.
        async def run():
            async with streamable_http_client(f"http://127.0.0.1:{port}/mcp") as (read, write, _):
                async with ClientSession(read, write) as session:
                    await validate_session(session)
        asyncio.run(asyncio.wait_for(run(), 30))
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


# Verifies gzip tar ingestion including a root-dir entry.
def test_tar_archive_and_root(cfg, tmp_path):
    """Assert a gzip tarball (with a root dir entry) indexes its contained file.

    Builds a tar.gz with a reference.txt and asserts the content is indexed and
    searchable as "tarball".
    """
    import tarfile

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as archive:
        root = tarfile.TarInfo(".")
        root.type = tarfile.DIRTYPE
        archive.addfile(root)
        data = b"Tarball reference content and documentation"
        item = tarfile.TarInfo("./reference.txt")
        item.size = len(data)
        archive.addfile(item, io.BytesIO(data))
    path = tmp_path / "docs.tar.gz"
    path.write_bytes(buf.getvalue())
    assert index_source(cfg, Source(name="tar", location=str(path))).added == 1
    assert search(cfg, "tarball")


# Verifies Sphinx inventory parsing rejects truncated and malformed input.
def test_sphinx_inventory_limits():
    """Assert inventory() raises ValueError on truncated and non-inventory input.

    Feeds a too-short compressed inventory and a non-inventory byte string, and
    asserts both raise ValueError.
    """
    with pytest.raises(ValueError):
        list(inventory(packed_inventory(), 3))
    with pytest.raises(ValueError):
        list(inventory(b"not an inventory", 10000))
