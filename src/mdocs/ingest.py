"""Bounded local/HTTP acquisition, Tika extraction, safe archives and Sphinx."""
from __future__ import annotations

# - io: BytesIO buffers for parsing archives/inventories in memory.
# - logging: module logger (LOG) for warnings/info.
# - mimetypes: guesses file MIME types for Tika.
# - re: regex for headings and Sphinx inventory lines.
# - tarfile, zipfile: inspect archives without extracting to disk.
# - zlib: decompresses Sphinx inventories.
# - collections.deque: bounded crawl queue for web_documents.
# - dataclasses.dataclass, field: decorates IndexReport.
# - pathlib.Path, PurePosixPath: paths and safe archive member normalization.
# - urllib.parse: URL joining/splitting/normalization for crawling.
import io
import logging
import mimetypes
import re
import tarfile
import zipfile
import zlib
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit, urlunsplit

# - httpx: HTTP client for local/remote acquisition.
import httpx
# - trafilatura: extracts main text from HTML to markdown.
import trafilatura
# - lxml: HTML parsing (html.fromstring) and XPath queries.
from lxml import html

from .chunking import split_text
from .config import Settings, Source
from .db import Document, init_db, remove_missing, save_document

# File extension buckets: text, HTML, binary, archives, and the web-crawl skip list.
LOG = logging.getLogger(__name__)
TEXT_EXT = {".txt", ".md", ".mdx", ".markdown", ".rst", ".adoc", ".asciidoc", ".csv", ".tsv",
            ".json", ".yaml", ".yml", ".xml", ".log", ".ini", ".toml", ".tex",
            ".py", ".sh", ".tf", ".go", ".java", ".js", ".ts", ".c", ".h", ".cpp"}
HTML_EXT = {".html", ".htm", ".xhtml"}
BINARY_EXT = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt",
              ".ods", ".odp", ".rtf", ".epub", ".chm", ".msg", ".eml", ".mhtml"}
ARCHIVE_EXT = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
WEB_SKIP = {".css", ".js", ".png", ".jpeg", ".jpg", ".gif", ".svg", ".woff", ".woff2",
            ".ico", ".mp4", ".webp", ".map", ".wasm", ".ico"}


# Per-source indexing tally (added/updated/unchanged/removed/errors/complete).
# Returned by ingest.index_source and emitted by cli.index.
@dataclass
class IndexReport:
    """Tally of one indexing run for a single source.

    Counts added/updated/unchanged/removed documents; ``errors`` is capped at 100
    messages; ``complete`` is False on any error or partial scan. The ``error``
    method records a failure and flags the run incomplete.
    """
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    errors: list[str] = field(default_factory=list)
    complete: bool = True

    def error(self, label: str, exc: Exception) -> None:
        """Record a per-document failure: log it, flag the run incomplete, and append
        a truncated (≤1000 char) message to ``errors``. Returns nothing.
        """
        self.complete = False
        msg = f"{label}: {type(exc).__name__}: {exc}"
        LOG.warning("%s", msg)
        if len(self.errors) < 100:
            self.errors.append(msg[:1000])


# Builds a bounded httpx.Client with a fixed User-Agent, no auto-redirect, and an
# optional custom CA bundle. Consumed by index_source and retrieval remote calls.
def client(settings: Settings) -> httpx.Client:
    """Return a shared, configured httpx.Client for acquisition.

    Honors cfg.ca_bundle (custom CA) or defaults to system verification, sets
    cfg.timeout, disables automatic redirects, and sends a "mdocs/0.1" User-Agent.
    Returns an httpx.Client.
    """
    import ssl

    verify = ssl.create_default_context(cafile=str(settings.ca_bundle)) if settings.ca_bundle else True
    return httpx.Client(timeout=settings.timeout, verify=verify, follow_redirects=False,
                        headers={"User-Agent": "mdocs/0.1 documentation indexer"})


# True when the name ends with a known archive extension.
def is_archive(name: str) -> bool:
    """Return True if name has a recognized archive extension.

    Returns a bool.
    """
    return name.lower().endswith(ARCHIVE_EXT)


# True when the name is an archive or a supported text/HTML/binary type.
def supported(name: str) -> bool:
    """Return True if name is an archive or a supported file type.

    Used to filter local files and web links. Returns a bool.
    """
    return is_archive(name) or Path(name).suffix.lower() in TEXT_EXT | HTML_EXT | BINARY_EXT


# Reads up to max_bytes from a file-like object, raising if the input is larger.
def bounded_read(f, max_bytes: int) -> bytes:
    """Read at most ``max_bytes`` bytes from file-like ``f``.

    Reads one extra byte to detect overflow and raises ValueError if exceeded.
    Returns the bytes read.
    """
    data = f.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"input exceeds {max_bytes} bytes")
    return data


# Streams an HTTP response to bytes, enforcing a size limit and raising on HTTP
# errors or overflow.
def response_bytes(response: httpx.Response, limit: int) -> bytes:
    """Stream a response to bytes within ``limit``, raising on HTTP errors.

    Calls raise_for_status, accumulates blocks, and raises ValueError if the limit
    is exceeded. Returns bytes.
    """
    response.raise_for_status()
    out = bytearray()
    for block in response.iter_bytes():
        if len(out) + len(block) > limit:
            raise ValueError(f"HTTP response exceeds {limit} bytes")
        out.extend(block)
    return bytes(out)


# Sends binary content to a Tika server (PUT) and returns extracted plain text.
def tika_extract(http: httpx.Client, cfg: Settings, data: bytes, name: str) -> str:
    """Extract plain text from binary content via a Tika-compatible PUT endpoint.

    Guesses MIME from name, streams data to cfg.tika_url, and returns the decoded
    text within cfg.max_download_bytes. Returns a str.
    """
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    with http.stream("PUT", cfg.tika_url, content=data,
                     headers={"Accept": "text/plain", "Content-Type": mime}) as response:
        return response_bytes(response, cfg.max_download_bytes).decode("utf-8", errors="replace")


# Extracts title, markdown text, and links from HTML bytes; falls back to raw text
# content if trafilatura yields nothing.
def html_extract(data: bytes, url: str) -> tuple[str, str, list[str], object]:
    """Extract title, markdown text, links, and the parsed tree from HTML bytes.

    Uses trafilatura for markdown (tables + links); on empty result, strips
    script/style/nav/footer/header and returns text_content(). Returns
    (title, text, links, tree).
    """
    from lxml.etree import ParserError

    try:
        tree = html.fromstring(data, base_url=url)
    except ParserError as exc:
        raise ValueError("invalid or empty HTML") from exc
    title = tree.xpath("normalize-space(//title)") or tree.xpath("normalize-space(//h1)") or url
    links = tree.xpath("//a[@href]/@href")
    text = trafilatura.extract(data, url=url, output_format="markdown",
                               include_comments=False, include_tables=True, include_links=True)
    if not text:
        for junk in tree.xpath("//script|//style|//nav|//footer|//header"):
            junk.drop_tree()
        text = tree.text_content()
    return title, text, links, tree


# Turns raw bytes into a Document: HTML→markdown, text→plain (with Markdown flag),
# or binary→Tika-extracted text.
def decode_document(http: httpx.Client, cfg: Settings, data: bytes, uri: str,
                    name: str, mtime: float | None = None, content_type: str = "") -> Document:
    """Decode raw content into a Document based on extension or content type.

    HTML → markdown Document; text/Markdown → plain (markdown flag set for .md/.
    markdown, first H1 used as title); binary → Tika-extracted text. Returns a Document.
    """
    ext = Path(name).suffix.lower()
    if ext in HTML_EXT or "text/html" in content_type or "application/xhtml+xml" in content_type:
        title, text, _, _ = html_extract(data, uri)
        return Document(uri, title, text, True, mtime)
    if ext in TEXT_EXT or content_type.startswith("text/plain"):
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        text = data.decode(encoding)
        md = ext in {".md", ".markdown", ".mdx"}
        first = re.search(r"^#\s+(.+)$", text, re.M) if md else None
        return Document(uri, first[1] if first else Path(name).name, text, md, mtime)
    return Document(uri, Path(name).name, tika_extract(http, cfg, data, name), False, mtime)


# Sanitizes an archive member name, rejecting absolute paths, .. traversal, and
# drive/UNC prefixes to prevent path-escape attacks.
def safe_member(name: str) -> str:
    """Validate and normalize an archive member name against path escapes.

    Rejects absolute paths, .. components, and drive/colon prefixes; normalizes
    backslashes. Returns the safe posix path string.
    """
    p = PurePosixPath(name.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or (p.parts and ":" in p.parts[0]):
        raise ValueError(f"unsafe archive member: {name}")
    return str(p)


# Yields (name, bytes) for supported files inside a zip/tar without writing to
# disk, enforcing member count, cumulative size, per-member size, duplicates, and
# symlink/non-regular rejection.
def archive_entries(data: bytes, name: str, cfg: Settings):
    """Yield supported members from an in-memory zip/tar under size/limit guards.

    Skips directories and nested archives; raises on expansion-limit, oversized,
    duplicate, symlink (zip), or non-regular (tar) members. Returns a generator of
    (name, bytes) pairs.
    """
    total = 0
    count = 0
    seen = set()

    def check(member_name: str, size: int) -> str:
        nonlocal total, count
        count += 1
        total += size
        if count > cfg.max_archive_members or total > cfg.max_archive_bytes:
            raise ValueError("archive expansion limit exceeded")
        if size > cfg.max_download_bytes:
            raise ValueError("archive member too large")
        safe = safe_member(member_name)
        if safe in seen:
            raise ValueError(f"duplicate archive member: {safe}")
        seen.add(safe)
        return safe

    if name.lower().endswith(".zip"):
        import stat

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                item = check(info.filename, info.file_size)
                if info.is_dir():
                    continue
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ValueError(f"symlink in archive: {item}")
                if supported(item) and not is_archive(item):
                    with archive.open(info) as f:
                        yield item, bounded_read(f, cfg.max_download_bytes)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r|*") as archive:
            for info in archive:
                item = check(info.name, info.size)
                if info.isdir():
                    continue
                if not info.isfile():
                    raise ValueError(f"non-regular archive member: {item}")
                if supported(item) and not is_archive(item):
                    f = archive.extractfile(info)
                    if f:
                        with f:
                            yield item, bounded_read(f, cfg.max_download_bytes)


# Yields Documents from a blob: recurses into archives via archive_entries, or
# decodes a single file. Per-entry errors are reported, not fatal.
def ingest_blob(http: httpx.Client, cfg: Settings, data: bytes, uri: str, name: str,
                report: IndexReport, mtime: float | None = None, content_type: str = ""):
    """Yield Documents from a blob, expanding archives and reporting per-entry errors.

    Archives are expanded via archive_entries; non-archives decode directly.
    Returns a generator.
    """
    if is_archive(name):
        for entry, payload in archive_entries(data, name, cfg):
            try:
                yield decode_document(http, cfg, payload, f"{uri}!/{entry}", entry, mtime)
            except Exception as exc:
                report.error(f"{uri}!/{entry}", exc)
    else:
        yield decode_document(http, cfg, data, uri, name, mtime, content_type)


# Yields Documents from a local file or directory tree, skipping dotfiles,
# symlinks, and unsupported files.
def local_documents(http: httpx.Client, cfg: Settings, source: Source, report: IndexReport):
    """Yield Documents from a local file or directory walk.

    Resolves source.location strictly; for a directory, walks it depth-first (no
    symlink following, no dotfiles) and yields supported files. Returns a generator.
    """
    root = Path(source.location).expanduser().resolve(strict=True)
    if root.is_file():
        paths = [root]
    elif root.is_dir():
        import os

        paths = []
        def walk_error(exc):
            report.error(str(root), exc)
        for directory, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and
                             not (Path(directory) / d).is_symlink())
            paths.extend(Path(directory) / n for n in sorted(names)
                         if not n.startswith(".") and supported(n))
    else:
        raise ValueError("source is not a regular file or directory")
    for path in paths:
        if path.is_symlink() or not path.is_file():
            continue
        try:
            with path.open("rb") as f:
                data = bounded_read(f, cfg.max_download_bytes)
            yield from ingest_blob(http, cfg, data, path.as_uri(), path.name, report, path.stat().st_mtime)
        except Exception as exc:
            report.error(str(path), exc)


# Normalizes an HTTP(S) URL without credentials to a canonical scheme/host/port form.
def normalize_url(value: str) -> str:
    """Normalize an HTTP(S) URL to a canonical host form, rejecting credentials.

    Lowercases scheme/host, appends non-default ports, and raises ValueError on
    non-http(s) or credential-bearing URLs. Returns a str.
    """
    p = urlsplit(value)
    if p.scheme.lower() not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError("only HTTP(S) URLs without credentials are supported")
    host = p.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if p.port and not ((p.scheme == "http" and p.port == 80) or (p.scheme == "https" and p.port == 443)):
        host += f":{p.port}"
    return urlunsplit((p.scheme.lower(), host, p.path or "/", p.query, ""))


# True when candidate shares base's scheme/netloc and falls under one of prefixes.
def scoped(base: str, candidate: str, prefixes: list[str]) -> bool:
    """Return True if candidate is in scope of base for the given path prefixes.

    Requires the same scheme+netloc; normalizes and decodes the path and checks it
    against each prefix. Returns a bool.
    """
    from urllib.parse import unquote
    import posixpath

    b, c = urlsplit(base), urlsplit(candidate)
    if (b.scheme, b.netloc) != (c.scheme, c.netloc):
        return False
    path = posixpath.normpath(unquote(c.path))
    return any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/")
               for p in prefixes)


# Fetches one page, following in-scope redirects (max 6) and enforcing scope.
def get_page(http: httpx.Client, cfg: Settings, url: str, base: str, prefixes: list[str]):
    """Fetch a page, following in-scope redirects up to six times.

    Raises ValueError on out-of-scope redirects or too many redirects; returns
    (final_url, bytes, content_type).
    """
    for _ in range(6):
        if not scoped(base, url, prefixes):
            raise ValueError("redirect outside source scope")
        with http.stream("GET", url) as response:
            if response.is_redirect:
                url = normalize_url(urljoin(url, response.headers["Location"]))
                continue
            return url, response_bytes(response, cfg.max_download_bytes), response.headers.get("content-type", "")
    raise ValueError("too many redirects")


# Parses a compressed Sphinx inventory v2, yielding (project, version, name, role,
# uri, display) tuples.
def inventory(data: bytes, limit: int):
    """Parse a zlib-compressed Sphinx inventory v2 into entry tuples.

    Validates the header and compression, decompresses within ``limit``, and yields
    (project, version, name, role, uri, display). Returns a generator.
    """
    stream = io.BytesIO(data)
    if stream.readline().strip() != b"# Sphinx inventory version 2":
        raise ValueError("only Sphinx inventory v2 is supported")
    project = stream.readline().decode().partition(":")[2].strip()
    version = stream.readline().decode().partition(":")[2].strip()
    if b"zlib" not in stream.readline():
        raise ValueError("not a compressed Sphinx inventory")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(stream.read(), limit + 1)
    if len(raw) > limit or decoder.unconsumed_tail or not decoder.eof:
        raise ValueError("invalid or oversized Sphinx inventory")
    for line in raw.decode("utf-8").splitlines():
        m = re.fullmatch(r"(.+?)\s+(\S+:\S+)\s+(-?\d+)\s+(\S+)\s+(.*)", line)
        if m:
            name, role, _, uri, display = m.groups()
            yield project, version, name, role, uri[:-1] + name if uri.endswith("$") else uri, display


# Extracts the readable body text for a Sphinx object target anchor from its page.
def object_body(tree, fragment: str, name: str) -> str:
    """Return the body text for a Sphinx object's anchor node in a page.

    Handles dt/dd pairs and section/div/dl wrapping; returns "" if not found.
    Returns a str.
    """
    from urllib.parse import unquote

    matches = tree.xpath("//*[@id=$anchor]", anchor=unquote(fragment)) if fragment else []
    if not matches:
        return ""
    node = matches[0]
    if node.tag == "dt" and node.getparent() is not None:
        following = node.getnext()
        return node.text_content() + ("\n" + following.text_content()
                                     if following is not None and following.tag == "dd" else "")
    if node.tag not in ("section", "div", "dl"):
        parent = node.getparent()
        if parent is not None and parent.tag in ("section", "div", "dl"):
            node = parent
    return node.text_content().strip()


# Crawls a web/sphinx source within scope and page/depth budgets, yielding HTML and
# Sphinx inventory-backed documents. Marks the run incomplete if in-scope links
# remain uncrawled.
def web_documents(http: httpx.Client, cfg: Settings, source: Source, report: IndexReport):
    """Crawl a web or Sphinx source and yield indexed Documents.

    Builds a scope-limited BFS queue (or resolves an objects.inv for Sphinx),
    extracts HTML documents, and adds inventory-backed documents for exact targets.
    Returns a generator.
    """
    base = normalize_url(source.location)
    p = urlsplit(base)
    # A trailing-slash URL is a site root; a direct document restricts to its containing directory.
    prefix = p.path if p.path.endswith("/") else p.path.rsplit("/", 1)[0] + "/"
    prefixes = source.allowed_paths or [prefix]
    queue = deque([(base, 0)])
    seen = set()
    pages: dict[str, object] = {}
    objects = []
    if source.kind == "sphinx":
        inv_url = urljoin(base, "objects.inv")
        if p.path.endswith("/objects.inv"):
            inv_url = base
            queue.clear()
            base = normalize_url(urljoin(base, "./"))
        try:
            _, raw, _ = get_page(http, cfg, inv_url, base, prefixes)
            objects = list(inventory(raw, cfg.max_archive_bytes))
        except Exception as exc:
            report.error(inv_url, exc)
        # Prioritize actual object targets over generic crawl links.
        for _, _, _, _, target, _ in objects:
            try:
                target_url = normalize_url(urljoin(inv_url, target))
                if scoped(base, target_url, prefixes):
                    queue.append((target_url, 0))
            except ValueError:
                continue
    import time

    while queue and len(seen) < source.max_pages:
        url, depth = queue.popleft()
        if url in seen or not scoped(base, url, prefixes):
            continue
        seen.add(url)
        try:
            if len(seen) > 1 and source.crawl_delay:
                time.sleep(source.crawl_delay)
            final, payload, ct = get_page(http, cfg, url, base, prefixes)
            if final != url and final in pages:
                continue
            name = urlsplit(final).path.rsplit("/", 1)[-1] or "index.html"
            if "text/html" in ct or Path(name).suffix in HTML_EXT:
                title, body, links, tree = html_extract(payload, final)
                pages[final] = tree
                pages[url] = tree
                yield Document(final, title, body, True)
                if depth < source.max_depth:
                    for href in links:
                        try:
                            dest = normalize_url(urljoin(final, href))
                            if (dest not in seen and scoped(base, dest, prefixes)
                                    and Path(urlsplit(dest).path).suffix.lower() not in WEB_SKIP):
                                queue.append((dest, depth + 1))
                        except ValueError:
                            continue
            else:
                yield from ingest_blob(http, cfg, payload, final, name, report, content_type=ct)
        except Exception as exc:
            report.error(url, exc)
    if any(url not in seen and scoped(base, url, prefixes) for url, _ in queue):
        report.complete = False
    if source.kind == "sphinx":
        object_uris = set()
        for project, version, name, role, target, display in objects:
            try:
                absolute = urljoin(inv_url, target)
                page_url = normalize_url(absolute)
                if not scoped(base, page_url, prefixes):
                    continue
                tree = pages.get(page_url)
                fragment = urlsplit(absolute).fragment
                # Do not invent anchors or overwrite an already indexed page.
                if absolute in object_uris or (not fragment and tree is not None):
                    continue
                object_uris.add(absolute)
                body = object_body(tree, fragment, name) if tree is not None else ""
                # Inventory entries still provide exact citations even for pages outside crawl budget.
                content = f"{project} {version}\n{role}: {name}\n"
                if display != "-":
                    content += display + "\n"
                content += body or "Inventory entry only; retrieve linked source for full documentation."
                yield Document(absolute, name, content)
            except Exception as exc:
                report.error(name, exc)


# Main entry point: indexes one source (local or web) into the DB and returns an
# IndexReport. Optional --sync deactivates removed local files only.
def index_source(cfg: Settings, source: Source, sync: bool = False) -> IndexReport:
    """Index a single source into the database and return an IndexReport.

    Resolves kind (auto→local/web), acquires documents via local_documents or
    web_documents, chunks and saves each, and optionally removes missing local files
    when sync is set. Returns an IndexReport (cli.index exits 4 on any source error).
    """
    init_db(cfg.db_path)
    report = IndexReport()
    seen: set[str] = set()
    kind = source.kind
    if kind == "auto":
        kind = "web" if source.location.startswith(("http://", "https://")) else "local"
    if kind == "local":
        source = source.model_copy(update={"location": str(Path(source.location).expanduser().resolve())})
    with client(cfg) as http:
        docs = local_documents(http, cfg, source, report) if kind == "local" else web_documents(http, cfg, source, report)
        try:
            for doc in docs:
                seen.add(doc.uri)
                parts = split_text(doc.text, cfg.chunk_chars, doc.markdown)
                if not parts:
                    report.error(doc.uri, ValueError("no text extracted"))
                    continue
                status = save_document(cfg.db_path, source.name, source.version, doc, parts)
                setattr(report, status, getattr(report, status) + 1)
        except Exception as exc:
            report.error(source.location, exc)
    # A partial scan must never invalidate a working index. Web depth limits cannot guarantee completeness.
    if sync and report.complete and kind == "local":
        report.removed = remove_missing(cfg.db_path, source.name, source.version, seen)
    elif sync and kind != "local":
        LOG.info("Remote sync updates fetched documents; remote deletion is deliberately disabled")
    return report
