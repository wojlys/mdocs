[Back to README](../README.md)

# Tutorial — getting started and testing mdocs 0.1.0

This tutorial takes you from an empty SQLite database to a working MCP server. Each stage includes commands, explanations of their parameters, and criteria for checking the results yourself. You can stop at local search or extend the configuration with Apache Tika, embeddings, and reranking.

The examples are based on actual tests of mdocs 0.1.0 performed on December 26, 2026, on Linux with rootless Podman. Follow the stages in order using a new database. The results apply to the first run; repeating an import or continuing with a previously used database will change the counters. The MCP Inspector screenshots come from these tests. The tutorial uses a separate database and reproducible sample data, so identifiers, scores, chunk counts for external documentation, and response times may differ from those shown in the screenshots.

## Table of contents

- [1. Environment setup](#1-environment-setup)
- [2. First indexing and search](#2-first-indexing-and-search)
- [3. Inspecting the SQLite database](#3-inspecting-the-sqlite-database)
- [4. Indexing a single web page](#4-indexing-a-single-web-page)
- [5. Sphinx documentation](#5-sphinx-documentation)
- [6. Indexing archives](#6-indexing-archives)
- [7. PDF and Office via Apache Tika](#7-pdf-and-office-via-apache-tika)
- [8. Revisions, synchronization, and versions](#8-revisions-synchronization-and-versions)
- [9. Semantic search and reranking](#9-semantic-search-and-reranking)
- [10. Backup and FTS5 rebuild](#10-backup-and-fts5-rebuild)
- [11. MCP Inspector tests — STDIO](#11-mcp-inspector-tests--stdio)
- [12. MCP Inspector tests — Streamable HTTP](#12-mcp-inspector-tests--streamable-http)
- [13. Summary](#13-summary)

```mermaid
flowchart LR
    A["1–3<br/>Local database<br/>and BM25"] --> B["4–8<br/>Web · archives · Tika<br/>Revisions and synchronization"]
    B --> C["9<br/>Embeddings<br/>and reranking (opt.)"]
    C --> D["10–12<br/>Backup · MCP Inspector<br/>STDIO / HTTP"]
    B -->|Without models| D
```

## 1. Environment setup

### 1.1. Requirements

- Linux, Bash, and a working rootless Podman installation.
- The mdocs 0.1.0 project source with its `Containerfile`, or an already built image in the local image store. The optional diagnostic image is built from the supplied `Containerfile-tools`.
- `tar`, `zip`, or another suitable archive utility; `curl` and `jq` for HTTP diagnostics.
- Optional: Apache Tika, an OpenAI API-compatible embedding endpoint, and a Cohere API-compatible reranking endpoint.
- For MCP Inspector tests: Node.js, npm/npx, and a browser, preferably running locally on the same host.

The basic tests require neither internet access (once the image is built) nor AI services. Web, Sphinx, Tika, and model services require connectivity to the relevant hosts. Inspector is installed separately.

### 1.2. Building the image and checking the version

From the repository directory:

```bash
podman build -f Containerfile -t localhost/mdocs:0.1.0 .
podman images | grep mdocs
podman run --rm --network none localhost/mdocs:0.1.0 --version
podman run --rm --network none localhost/mdocs:0.1.0 --help
```

If the image is already built, skip the first command. Expected version: `0.1.0`.

The `--version` option immediately following the image name displays the program version. The same option used **after** the `index` or `search` command has a different meaning: it specifies the documentation version label.

### 1.3. Test directories

Work in a fresh directory, not on a production database. Run all commands in this tutorial as the same rootless Podman user. If the directory already contains data, choose a new path before continuing.

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.0
export TEST_DIR="$HOME/mdocs-tutorial"

mkdir -p "$TEST_DIR"/{data,docs,archives,binary}
chmod 755 "$TEST_DIR"/{docs,archives,binary}
podman unshare chown 10001:10001 "$TEST_DIR/data"
```

| Host directory | Container path | Contents |
| --- | --- | --- |
| `$TEST_DIR/data` | `/data` | Persistent SQLite database and configuration |
| `$TEST_DIR/docs` | `/docs` | Local text documents |
| `$TEST_DIR/archives` | `/archives` | ZIP and TAR.GZ archives |
| `$TEST_DIR/binary` | `/binary` | PDF, DOCX, XLSX, PPTX |

The image runs mdocs as a user with UID/GID 10001 inside the container. `podman unshare chown` assigns ownership of the data directory according to rootless Podman's ID mapping. Different owner IDs may be visible on the host. Do not change permissions on the entire home directory or run the container as root merely to work around a permissions issue.

### 1.4. Initialization

```bash
podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" "$MDOCS_IMAGE" config init

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" "$MDOCS_IMAGE" db init

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" "$MDOCS_IMAGE" db stats
```

Expected paths: `/data/config.toml`, `/data/mdocs.sqlite3`.

```json
{
  "active_documents": 0,
  "revisions": 0,
  "chunks": 0,
  "embeddings": 0
}
```

- `config init` — creates a sample TOML configuration. It does not overwrite an existing file.
- `db init` — creates the database schema and enables WAL mode.
- `db stats` — displays data counters; active documents include only current revisions, while the other counters also include retained history.

In the Podman options, `--rm` removes the container after the command finishes, not the bind-mounted data. `--network none` isolates the container from the network. `:ro` mounts a path read-only, and `:z` applies a shared SELinux label. The database must remain writable, including while the server is running. Several containers use the same database, so when SELinux is enabled we use the shared label `:z` rather than the private label `:Z`.

**SELinux note:** SELinux is commonly used on Fedora and RHEL, among other distributions, but its availability is not limited to this family. If SELinux is not enabled on your host, you may omit `:z` in all examples. For instance, replace `/data:z` with `/data` and `/docs:ro,z` with `/docs:ro`. Do not remove `:ro` from mounts intended to be read-only. If available, the `getenforce` command lets you check the SELinux mode. See also: [Podman mount options documentation](https://docs.podman.io/en/latest/markdown/podman-run.1.html).

### 1.5. Command shortcuts used in this tutorial

Define the following functions in your active Bash terminal. They are not part of mdocs; they simply avoid repeating Podman commands.

```bash
NET_ARGS=()
CA_ARGS=()

mdocs_local() {
  podman run --rm --network none \
    -v "$TEST_DIR/data:/data:z" \
    -v "$TEST_DIR/docs:/docs:ro,z" \
    -v "$TEST_DIR/archives:/archives:ro,z" \
    -v "$TEST_DIR/binary:/binary:ro,z" \
    -e MDOCS_TIKA_URL \
    "$MDOCS_IMAGE" "$@"
}

mdocs_net() {
  podman run --rm "${NET_ARGS[@]}" \
    -v "$TEST_DIR/data:/data:z" \
    -v "$TEST_DIR/docs:/docs:ro,z" \
    -v "$TEST_DIR/archives:/archives:ro,z" \
    -v "$TEST_DIR/binary:/binary:ro,z" \
    -e MDOCS_TIKA_URL "${CA_ARGS[@]}" \
    "$MDOCS_IMAGE" "$@"
}
```

The first function disables networking, while the second uses the container's default network unless otherwise specified. The empty `NET_ARGS` and `CA_ARGS` arrays allow us to optionally specify a separate Podman network and mount CA certificates later. The `-e MDOCS_TIKA_URL` option passes the value of this variable from the host shell if it has been set; we will use it in section 7. All arguments following the function name are passed unchanged to mdocs. In a new terminal session, recreate the variables and functions if needed.

```bash
mdocs_local config show
mdocs_local index --help
mdocs_local search --help
```

`config show` displays the effective configuration, masking a non-empty API key. In mdocs 0.1.0, the sample configuration contains specific default service addresses from the original development environment; adapt them to your infrastructure before use. Their presence alone does not enable semantic search or reranking.

## 2. First indexing and search

### 2.1. Two local documents

```bash
cat > "$TEST_DIR/docs/storage.txt" <<'TXT'
TrueNAS SCALE manages persistent storage.

The HDD pool uses RAIDZ2 redundancy.
The NVMe pool provides storage for applications.
TXT

cat > "$TEST_DIR/docs/vyos.md" <<'MD'
# VyOS Firewall

## Backend network

The example backend network uses subnet 192.0.2.0/24.
The firewall zone is named ai-backend.

## MCP access

LiteLLM connects to MCP servers over the backend network.
MD

chmod 644 "$TEST_DIR/docs/"{storage.txt,vyos.md}
```

The files contain fictional demonstration data based on the structure of the documents used in testing. They are not instructions for configuring an actual network.

### 2.2. Indexing a directory

```bash
mdocs_local index /docs --source homelab --version 1.0
```

| mdocs element | Meaning |
| --- | --- |
| `index /docs` | Index files in the directory available inside the container. |
| `--source homelab` | Assign them to the logical namespace `homelab` in SQLite. |
| `--version 1.0` | Assign an additional text label, also used as a filter. |
| `--kind auto` | Default mode: reads files for a local path and uses web mode for a URL. It does not need to be specified explicitly. |

```json
{
  "source": "homelab",
  "version": "1.0",
  "added": 2,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

| Field | Interpretation |
| --- | --- |
| `added` | New documents or reactivated latest identical revisions |
| `updated` | Documents for which another revision was saved |
| `unchanged` | Documents whose indexed content has an identical hash |
| `removed` | Documents deactivated by synchronization |
| `errors` | Recorded read, download, or extraction errors |
| `complete` | Whether the scan finished without errors or a remaining web crawl queue due to the page limit |

`complete: true` means indexing completed successfully within the specified scope of the source. It does not confirm that content outside that scope was retrieved. `complete: false` may indicate a useful but incomplete index; documents already saved are not automatically rolled back.

```bash
mdocs_local db stats
```

```json
{
  "active_documents": 2,
  "revisions": 2,
  "chunks": 4,
  "embeddings": 0
}
```

### 2.3. What are a namespace, version, and chunk?

- `source` is a logical namespace for grouping related documents. It neither creates a separate database nor restricts user permissions.
- `version` is an additional arbitrary text label of up to 128 characters. It can represent a software version, such as `3.13`, or a snapshot name, such as `stable` or `snapshot-2026-01`. mdocs does not interpret it as a number or automatically select the latest version.
  - If you omit `--version` when indexing an explicitly specified file, directory, or URL, mdocs stores an empty string (`""`). The document has no version label.
  - If you omit `--version` when searching, mdocs applies no version filter and searches active documents across all `version` values, including unlabeled documents.
  - If you specify `--version` when searching, mdocs restricts results to documents with exactly that value. An explicit `--version ""` searches only unlabeled documents.
  - For a source defined in the configuration and indexed without an explicit location, its configured `version` value is used.
- A `chunk` is a fragment of a document prepared **before searching**. A `snippet` is a shortened excerpt of a chunk returned in search results. They are not the same thing.

```mermaid
flowchart LR
    A["Markdown document"]
    B["# VyOS Firewall<br/>ordinal 0"]
    C["## Backend network<br/>ordinal 1"]
    D["## MCP access<br/>ordinal 2"]
    E["Query: firewall"]
    F["Chunk ranking<br/>and short snippets"]
    A --> B
    A --> C
    A --> D
    B --> F
    C --> F
    D --> F
    E --> F
```

`ordinal` is the zero-based position of a chunk within a document.

mdocs 0.1.0 splits Markdown documents at every recognized ATX heading from `#` through `######`, even when the section is short. The heading remains in the content, and the `heading` metadata contains the full path of parent headings, for example `VyOS Firewall / Backend network`. Headings inside recognized code blocks are ignored as section boundaries.

Longer sections and plain text are split further according to the maximum `chunk_chars` size (3600 characters by default), preferably at line or word boundaries. There is no overlap, minimum size, or configurable maximum heading level. As a result, a heading with no body text can become a separate chunk.

### 2.4. Full-text search

```bash
mdocs_local search --source homelab --version 1.0 \
  --mode keyword --limit 3 -- "RAIDZ2"
```

- `--source`, `--version` — restrict the search scope. Omitting a filter includes all of its values.
- `--mode keyword` — uses SQLite FTS5 and BM25 ranking, without model requests.
- `--limit 3` — return at most three results, not three documents; they may come from the same document.
- `--` — ends CLI option parsing. In mdocs 0.1.0, we recommend placing the query at the end of the command after this separator.

The newly created database contains two documents, but only `storage.txt` contains the search term. We therefore expect one match (identifiers and scores depend on the database contents):

```json
{
  "results": [
    {
      "chunk_id": 1,
      "doc_id": 1,
      "ordinal": 0,
      "title": "storage.txt",
      "heading": "",
      "source": "homelab",
      "uri": "file:///docs/storage.txt",
      "version": "1.0",
      "revision": 1,
      "snippet": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses [RAIDZ2] redundancy.\nThe NVMe pool provides storage for applications.",
      "score": 0.795422481,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

| Field | Meaning |
| --- | --- |
| `chunk_id` | Global chunk identifier |
| `doc_id` | Identifier of a specific document revision, used by `get` |
| `ordinal` | Zero-based chunk position within the revision |
| `title`, `heading` | Document title and section context |
| `uri` | Source address; for a file, its path inside the container |
| `revision` | Automatically assigned document revision number |
| `snippet` | Short excerpt; square brackets highlight words matched by FTS5 |
| `score` | A score dependent on the method and index, not a probability |
| `method` | Ranking method used for the result |
| `returned` | Number of results returned |
| `truncated` | Whether the response was limited by its size budget; it does not indicate the total number of matches in the database |

BM25 takes the title, heading, and text into account. A query for `firewall` can therefore find a section whose body does not contain that word if it appears in the title or heading path.

### 2.5. Retrieving a document

Save the identifier returned by the search:

```bash
STORAGE_ID=$(mdocs_local search --source homelab --version 1.0 \
  --mode keyword --limit 1 -- "RAIDZ2" | jq -r '.results[0].doc_id')

mdocs_local get "$STORAGE_ID" --offset 0 --max-chunks 1
```

`get` returns the document metadata and full text of the selected chunk, rather than just a snippet. `--offset 0` starts with the first chunk, `--max-chunks 1` restricts the result to one chunk, and `--char-offset` allows reading to resume within a chunk. In subsequent calls, use the `next_offset` and `next_char_offset` values returned by the program.

If a `get` result has `truncated: false` and `next_offset: null`, there are no further chunks to read from the specified position. This does not automatically mean that every document in a `search` result consists of just one chunk.

```bash
mdocs_local sources
```

`sources` lists existing active namespace and version combinations and the number of documents in each.

## 3. Inspecting the SQLite database

### 3.1. Diagnostic image

If you have the `localhost/mdocs-tools:0.1.0` variant with `sqlite3`, `curl`, `jq`, and `strace` installed, you can use it for diagnostics. It has the same entrypoint as the regular image. The standard `python:3.12-slim` base image provides the `/bin/sh` shell; do not assume that all diagnostic tools are available.

The repository supplies `Containerfile-tools` alongside the main `Containerfile`. It includes the configuration needed to build the diagnostic variant. You do not need to prepare another Containerfile yourself.

```bash
podman run --rm -it --network none \
  -v "$TEST_DIR/data:/data:z" \
  --entrypoint /bin/sh localhost/mdocs-tools:0.1.0
```

Inside the container:

```bash
ls -la /data
sqlite3 -readonly /data/mdocs.sqlite3
```

In the SQLite interface, run:

```sql
.databases
.tables
.schema documents
.schema chunks
.headers on
.mode column
SELECT id, source, version, revision, active, title FROM documents;
SELECT id, doc_id, ordinal, heading, length(text) AS chars FROM chunks;
.quit
```

Commands beginning with a dot are SQLite shell commands and do not require a semicolon. SQL queries end with a semicolon. If `.tables` shows nothing, check the output of `.databases`, the actual file path and size, and whether `db init` was run against the same database. Make sure that the `-wal` and `-shm` files, if present, are accessible in the same directory.

Alternatively, open the database directly on the host using `sqlite3 -readonly "$TEST_DIR/data/mdocs.sqlite3"`, provided you have the appropriate permissions. It is safer to inspect it inside a container with the same UID mapping as mdocs.

### 3.2. Tables

| Table | Contents |
| --- | --- |
| `schema_version` | SQLite schema version (not the application or documentation version) |
| `documents` | Metadata for each revision, URI, source, version, hash, active status, and processing time |
| `chunks` | Chunk content, sequence, title, and heading path |
| `chunks_fts` | FTS5 virtual table providing full-text search and BM25 ranking |
| `chunks_fts_data` | Internal FTS5 index data |
| `chunks_fts_idx` | Internal FTS5 segment index |
| `chunks_fts_docsize` | Token counts for FTS5 document columns |
| `chunks_fts_config` | Internal FTS5 settings |
| `embeddings` | BLOB vectors, their dimensions, chunk identifier, and model key |

Do not modify these tables manually during the tutorial. FTS5 is synchronized automatically by SQLite triggers.

```mermaid
erDiagram
    documents ||--o{ chunks : contains
    chunks ||--o{ embeddings : has
    chunks ||--|| chunks_fts : indexes
    documents {
        int id PK
        string source
        string uri
        string version
        int revision
        int active
    }
    chunks {
        int id PK
        int doc_id FK
        int ordinal
        string heading
        string text
    }
    embeddings {
        int chunk_id FK
        string model_key
        int dim
        blob vector
    }
```

The diagram shows logical relationships, not every column in the schema. `chunks_fts` is an index associated with the chunks table, not a separate copy of the parent documents.

SQLite in this project operates in Write-Ahead Logging (WAL) mode. The `mdocs.sqlite3-wal` file holds writes before they are transferred to the main database file, while `mdocs.sqlite3-shm` coordinates processes. Their presence, including a zero-length WAL file, is not an error. Do not delete them while the database is in use. For backups, use `db backup`.

## 4. Indexing a single web page

### 4.1. Retrieving one page

We start with the documentation for Python 3.13's `pathlib` library. The container needs connectivity to `docs.python.org`. For this test, we restrict the crawler to a specific page rather than launching an unrestricted site crawl.

```bash
mdocs_net index https://docs.python.org/3.13/library/pathlib.html \
  --source python --version 3.13 --kind web \
  --max-depth 0 --max-pages 1 \
  --allowed-path /3.13/library/pathlib.html
```

| Option | Meaning |
| --- | --- |
| `--kind web` | Extract from a web page without using Sphinx Inventory. |
| `--max-depth 0` | Retrieve the starting page without following links to other pages. |
| `--max-pages 1` | Visit at most one page URL from the queue. |
| `--allowed-path /3.13/library/pathlib.html` | Restrict requests to the specified URL path within the same scheme, host, and port. |

Expected report: `added: 1`, `errors: []`, `complete: true` on the first run. The actual test produced exactly this result.

### 4.2. Search and pagination

```bash
mdocs_local search --source python --version 3.13 \
  --mode keyword --limit 3 -- "PurePath"

PYTHON_ID=$(mdocs_local search --source python --version 3.13 \
  --mode keyword --limit 1 -- "PurePath" | jq -r '.results[0].doc_id')

mdocs_local get "$PYTHON_ID" --offset 10 --max-chunks 1
```

In the actual test, the search returned chunks with ordinals 3, 9, and 10 from the pathlib page; the last contained method descriptions, including `PurePath.joinpath`. Reading from position 10 returned one chunk with `truncated: true`, `next_offset: 11`, and `next_char_offset: 0`.

The current page content may differ. If the document has fewer chunks or the relevant passage is elsewhere, use the `ordinal` from your own results. You can continue reading with `--offset 11 --char-offset 0` or use the values actually returned by the program.

The `--max-output-tokens` option further limits the response size. It is a conservative budget based on the number of UTF-8 bytes serialized as JSON, not an exact model tokenizer; it cannot exceed the global configuration limit.

## 5. Sphinx documentation

### 5.1. What is an inventory?

Among other outputs, Sphinx generates HTML pages for technical documentation and an `objects.inv` file. Version 2 inventories contain a header and a compressed list of objects: their names, roles, relative URLs, anchors, and display names. A browser may download the inventory as a file. It is not an archive containing the entire documentation.

```mermaid
flowchart LR
    A["objects.inv<br/>symbol and URI list"]
    B["mdocs<br/>inventory parser"]
    C["HTML pages<br/>e.g. pathlib.html"]
    D["Anchored sections<br/>e.g. PurePath.joinpath"]
    E[("SQLite<br/>pages and objects")]
    A --> B
    B --> C --> D --> E
    C --> E
    B -->|Object metadata| E
```

In Sphinx mode, mdocs retrieves the inventory, selects page URLs within the allowed scope, extracts their contents, and also creates documents for objects identified by anchors. If a page has not been downloaded or an anchor cannot be found, the object entry may contain only metadata and a message indicating that the source needs to be read.

### 5.2. How to find objects.inv and determine the scope

First locate the root directory for the relevant documentation version. In a typical Sphinx publication, this might be `https://docs.python.org/3.13/`. Try locating `objects.inv` in that directory:

```bash
curl -fsS --max-time 30 \
  https://docs.python.org/3.13/objects.inv \
  -o "$TEST_DIR/objects.inv"
head -n 4 "$TEST_DIR/objects.inv"
```

Expect a header beginning with `# Sphinx inventory version 2`. Not every documentation site is built with Sphinx, and not every project publishes its inventory in the standard location.

If you do not know the desired scope, inspect the URLs of the relevant pages and identify their common path. For Python, this might be `/3.13/library/` for the standard library or the more specific `/3.13/library/pathlib.html` for one page. There is no need to open every section manually: you can inspect the URLs in the inventory (see the example below). mdocs 0.1.0 does not automatically suggest prefixes.

Optional inspection on a host with Python 3; run this on a trusted, downloaded inventory file:

```bash
python3 - "$TEST_DIR/objects.inv" <<'PY'
import re
import sys
import zlib
from collections import Counter
from urllib.parse import urljoin, urlsplit

base = "https://docs.python.org/3.13/"
with open(sys.argv[1], "rb") as f:
    for _ in range(4):
        print(f.readline().decode().strip())
    decoder = zlib.decompressobj()
    limit = 16 * 1024 * 1024
    compressed = f.read(limit + 1)
    if len(compressed) > limit:
        raise SystemExit("Compressed inventory exceeds inspection limit")
    raw = decoder.decompress(compressed, limit + 1)
    if len(raw) > limit or not decoder.eof:
        raise SystemExit("Inventory invalid or larger than inspection limit")

paths = Counter()
for line in raw.decode().splitlines():
    match = re.fullmatch(r"(.+?)\s+(\S+:\S+)\s+(-?\d+)\s+(\S+)\s+(.*)", line)
    if match:
        name, _, _, target, _ = match.groups()
        if target.endswith("$"):
            target = target[:-1] + name
        url = urljoin(base, target)
        if urlsplit(url).netloc == urlsplit(base).netloc:
            paths[urlsplit(url).path] += 1
for path, count in paths.most_common(15):
    print(f"{count:5d}  {path}")
PY
```

This is a helper tool independent of mdocs. It shows the frequency of paths in the inventory (URL anchors and query strings are not counted as separate paths). It assumes Sphinx Inventory v2 format and limits the amount of data processed. If the project publishes its inventory elsewhere, adjust the filename and base URL.

### 5.3. Indexing within a narrow scope

```bash
mdocs_net index https://docs.python.org/3.13/objects.inv \
  --source python-sphinx-test --version 3.13 --kind sphinx \
  --allowed-path /3.13/objects.inv \
  --allowed-path /3.13/library/pathlib.html \
  --max-pages 1 --max-depth 0
```

**How `--allowed-path` works:** the list of allowed paths is checked against the URLs of downloaded files, pages, objects, links, and redirects. It is not appended to the URL provided after `index`. Matching uses an exact path or a prefix ending at a complete path segment, within the same origin. You can specify the option multiple times. Here we permit both the inventory file itself and the specific pathlib page. If no allowlist is provided, the default scope is the directory derived from the initial URL.

In Sphinx mode, `--max-pages 1` restricts the number of page URLs visited, **not the number of objects in the inventory**. Many separate documents may refer to different anchors in the same HTML page.

The test on December 26, 2026, added 77 documents without errors and returned `complete: true`. Do not expect exactly that number when the documentation content has changed.

### 5.4. Searching for a specific symbol

```bash
mdocs_local search --source python-sphinx-test --version 3.13 \
  --mode keyword --limit 3 -- "PurePath.joinpath"
```

Example matches from the actual test:

| Rank | Title | URI (suffix) |
| --- | --- | --- |
| 1 | pathlib.PurePath.joinpath | `pathlib.html#pathlib.PurePath.joinpath` |
| 2 | pathlib — Object-oriented filesystem paths | `pathlib.html` |
| 3 | pathlib | `pathlib.html#module-pathlib` |

```bash
JOIN_ID=$(mdocs_local search --source python-sphinx-test --version 3.13 \
  --mode keyword --limit 10 -- "PurePath.joinpath" \
  | jq -r '.results[] | select(.title=="pathlib.PurePath.joinpath") | .doc_id' \
  | head -n 1)
mdocs_local get "$JOIN_ID" --max-chunks 1
```

If no result has that title, choose the appropriate `doc_id` from your own results and check the indexing scope. In the test, the complete method document contained one chunk, with `ordinal: 0`, `truncated: false`, and `next_offset: null`. Sphinx search can identify a symbol more precisely than searching only the full page content. The same information may nevertheless appear in several documents: mdocs 0.1.0 does not deduplicate such results.

## 6. Indexing archives

Both tests use the same contents of `storage.txt` and `vyos.md`, but we assign the archives to separate namespaces: `homelab-archive` (ZIP) and `homelab-tar` (TAR.GZ). Therefore, both reports should show `added: 2`, even though documents with identical content already exist in the `homelab` namespace.

mdocs 0.1.0 does not globally deduplicate documents based on their content across different namespaces or different URIs. Searching without `--source` includes all namespaces, so the same information may appear in the results multiple times. Use the `--source` filter to restrict results to a selected namespace.

### 6.1. ZIP

```bash
(cd "$TEST_DIR/docs" && zip "$TEST_DIR/archives/homelab.zip" storage.txt vyos.md)
mdocs_local index /archives/homelab.zip --source homelab-archive --version 1.0
mdocs_local search --source homelab-archive --version 1.0 \
  --mode keyword --limit 3 -- "RAIDZ2"
```

Expect `added: 2`. The match in storage.txt has the URI `file:///archives/homelab.zip!/storage.txt`. mdocs reads supported archive members and creates a separate document for each; it does not extract them to a directory.

### 6.2. TAR.GZ

```bash
tar -czf "$TEST_DIR/archives/homelab.tar.gz" \
  -C "$TEST_DIR/docs" storage.txt vyos.md

mdocs_local index /archives/homelab.tar.gz --source homelab-tar --version 1.0
mdocs_local search --source homelab-tar --version 1.0 --mode keyword -- "RAIDZ2"
```

Expect `added: 2`, `errors: []`. The same configurable limits apply to ZIP and TAR.GZ archives:

| Parameter | Default value | Meaning |
| --- | ---: | --- |
| `max_download_bytes` | 32 MiB | Maximum size of an individual file read or downloaded, including the archive itself, and of an individual decompressed member. |
| `max_archive_bytes` | 128 MiB | Maximum total declared size of all archive contents after decompression. |
| `max_archive_members` | 2000 | Maximum number of archive members, including directory entries. |

All three limits can be changed in the TOML file or through the corresponding environment variables `MDOCS_MAX_DOWNLOAD_BYTES`, `MDOCS_MAX_ARCHIVE_BYTES`, and `MDOCS_MAX_ARCHIVE_MEMBERS`. Size parameters are specified in bytes.

Compare the results when searching without a namespace filter:

```bash
mdocs_local search --version 1.0 --mode keyword --limit 10 -- "RAIDZ2"
```

Expect three matches containing the same information: from the local file in `homelab`, from the ZIP archive in `homelab-archive`, and from the TAR.GZ archive in `homelab-tar`. Their order depends on ranking. An explicit `--source homelab` filter leaves only the version from the local source.

The location path (URI) is part of a document's identity. Indexing identical content from an archive with a different name or path can create another document, even within the same namespace. In one test, a repeated import again returned `added: 2`; if this occurs, check the URI, source, version, and status of previous revisions, as an identical active document with the same URI and labels should be recognized as unchanged. There is no dedicated command for removing an entire namespace in mdocs 0.1.0. Use separate namespaces or a new database for experiments.

For details on configuring the limits and their permitted ranges, see [Configuration](CONFIGURATION.md).

## 7. PDF and Office via Apache Tika

### 7.1. Requirements and service availability

mdocs does not read the internal structure of binary files itself. It sends the file contents to Tika in an HTTP PUT request and receives text, which it then splits into chunks and indexes.

```mermaid
flowchart LR
    A["PDF · DOCX<br/>XLSX · PPTX"] --> B["mdocs index"]
    B -->|HTTP PUT: file| C["Apache Tika<br/>/tika"]
    C -->|text/plain| D["Chunking"]
    D --> E[("SQLite / FTS5")]
```

Basic Apache Tika text extraction requires neither an LLM nor embedding services. Tika can run locally as an independent container, including in an environment without internet access after the image has been downloaded.

- [Apache Tika](https://tika.apache.org/) — project website.
- [Official container image repository](https://github.com/apache/tika-docker).
- [The `apache/tika` image and available tags on Docker Hub](https://hub.docker.com/r/apache/tika/tags). The `-full` variant includes additional dependencies, including OCR tools.

The test environment used Apache Tika Server 3.4.0. If you already have a running service, enter **its full URL** (the host below is an example):

```bash
export MDOCS_TIKA_URL="http://tika.example.internal:9998/tika"
```

**Optional: a local Tika container.** If you do not have a running service, you can start one on a separate Podman network. This example uses the published image tag `3.4.0.0`, which contains Apache Tika Server 3.4.0:

```bash
podman network create mdocs-tika-net
podman run -d --name mdocs-tika --network mdocs-tika-net \
  docker.io/apache/tika:3.4.0.0

NET_ARGS=(--network mdocs-tika-net)
export MDOCS_TIKA_URL="http://mdocs-tika:9998/tika"
```

The mdocs container and diagnostic tool will use the same network and Tika container name. We do not publish Tika's port on the host; the service requires no LLM, but it does not provide built-in client authentication either, so expose it only within a trusted network. Wait for the service to start before testing.

With either setup, check endpoint availability from the container network:

```bash
podman run --rm "${NET_ARGS[@]}" --entrypoint curl localhost/mdocs-tools:0.1.0 \
  -fsS --max-time 10 "$MDOCS_TIKA_URL"
```

During testing, the response was `This is Tika Server (Apache Tika 3.4.0). Please PUT`. This confirmed endpoint reachability from the container network; a TCP connection alone, or even an HTTP 400 response, does not yet confirm successful extraction.

If the service requires a custom CA, configure TLS trust as described in [section 9.2](#92-endpoint-configuration-and-authentication). For the curl test, also pass `"${CA_ARGS[@]}"` in the Podman options and `--cacert "$MDOCS_CA_BUNDLE"` in the curl options. Setting up your own certificate authority and generating certificates are beyond the scope of this tutorial. Do not disable certificate verification. Send documents only to a trusted service under your control.

### 7.2. PDF

Place your own small PDF with a text layer in `$TEST_DIR/binary/sample.pdf` (for example, export a document containing the text `Podman prune removes unused images.`). Make the file readable by the container. The actual tests used technical PDF documents; a scanned PDF without text may require OCR configured in Tika.

```bash
chmod 644 "$TEST_DIR/binary/sample.pdf"

mdocs_net index /binary/sample.pdf --source pdf-test --kind auto

mdocs_local search --source pdf-test --mode keyword --limit 3 -- "prune"
```

The `mdocs_net` function passes the previously set `MDOCS_TIKA_URL` variable into the container. To use a different extraction endpoint for a single operation, you can override it with the `index` option `--extract-endpoint URL`. This is not necessary in the example. `--kind auto` selects how to access the local source; the detected file extension determines whether Tika is invoked. Expect `added: 1`, followed by a result titled sample.pdf. Although extraction requires networking, subsequent keyword searches use the stored text and work without Tika.

#### Queries beginning with hyphens

During testing, searching for Podman options with `search "--prune --all"` returned `NoSuchOption`. Quotation marks do not prevent the mdocs option parser from interpreting an argument starting with `--` as an option.

Safe command syntax:

```bash
mdocs_local search --source pdf-test --mode keyword -- "--prune --all"
```

The `--` separator solves the CLI syntax issue; **it does not enforce an exact match**. In mdocs 0.1.0, words are tokenized, combined with OR, and scored by BM25. Punctuation is not preserved in the query as an exact-match condition; there is no separate EXACT mode. You may receive a result containing only one of the words `prune` or `all`.

### 7.3. DOCX, XLSX, PPTX

Prepare three small documents in your editor, without private data. Example contents:

| File | Example text / data | Test query |
| --- | --- | --- |
| `sample.docx` | Account password reset procedure: "Reset a test account password." | `reset` |
| `sample.xlsx` | Spreadsheet: Project, Task, Progress columns; Product Development, Prototype Development, 100% row | `Prototype Development` |
| `sample.pptx` | Slide containing the text "Linux administration and automation" | `linux` |

Save them in `$TEST_DIR/binary`, then run:

```bash
chmod 644 "$TEST_DIR/binary/"{sample.docx,sample.xlsx,sample.pptx}

mdocs_net index /binary/sample.docx --source office-test
mdocs_local search --source office-test --mode keyword -- "reset"

mdocs_net index /binary/sample.xlsx --source office-test
mdocs_local search --source office-test --mode keyword -- "Prototype Development"

mdocs_net index /binary/sample.pptx --source office-test
mdocs_local search --source office-test --mode keyword -- "linux"
```

In each case, expect `added: 1` and a match containing text from the corresponding document. The tests confirmed successful retrieval of phrases from these three formats.

```bash
XLSX_ID=$(mdocs_local search --source office-test --mode keyword \
  -- "Prototype Development" | jq -r '.results[] | select(.title=="sample.xlsx") | .doc_id' \
  | head -n 1)
mdocs_local get "$XLSX_ID" --offset 0 --max-chunks 1
```

In the test XLSX file, the first chunk contained headers and rows with tab-separated values. However, this does not guarantee that every spreadsheet will be processed so that the first chunk always contains the headers, or that those headers will be repeated in later chunks. Tika extracts text, and mdocs applies general-purpose text splitting; mdocs 0.1.0 is not a parser for relational tables or Excel formulas. Similarly, it does not guarantee preservation of slide or PDF page boundaries.

### 7.4. Testing Tika unavailability

```bash
mdocs_local index /binary/sample.pdf --source tika-unavailable-test
```

We deliberately use `mdocs_local` with networking disabled. Expected response: `added: 0`, `errors` containing a connection error, and `complete: false`. The CLI exit code is 4. In the actual test, the error was `ConnectError: [Errno 101] Network is unreachable`.

This test confirms error handling without destroying existing data. Previously indexed PDF and Office documents remain available.

If you started a dedicated local Tika container solely for this tutorial, you can stop it after the extraction tests and restore the default network for the `mdocs_net` function:

```bash
podman stop mdocs-tika
NET_ARGS=()
```

## 8. Revisions, synchronization, and versions

In this section, we work exclusively with the local namespace `homelab` and the `version` (label) value `1.0`. Remember that `version` is an arbitrary string that lets you further restrict the search scope. Archives and other namespaces remain independent.

### 8.1. Reindexing without changes

```bash
mdocs_local index /docs --source homelab --version 1.0
```

Expect `added: 0`, `updated: 0`, `unchanged: 2`. mdocs compares the hash of the title, content, and chunking results rather than the file modification time alone. Changing only the modification time does not create a new revision, although retrieval metadata is updated.

### 8.2. Changing the content

```bash
sed -i 's/storage for applications/storage for isolated workloads/' \
  "$TEST_DIR/docs/storage.txt"

mdocs_local index /docs --source homelab --version 1.0
```

```json
{
  "source": "homelab",
  "version": "1.0",
  "added": 0,
  "updated": 1,
  "unchanged": 1,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

```mermaid
flowchart LR
    A["storage.txt<br/>revision 1<br/>active = 1"] -->|Content change| B["revision 2<br/>active = 1"]
    A --> C["revision 1<br/>active = 0"]
    B --> D["search"]
    C --> E["get / document_history"]
```

The previous revision, its chunks, and any embeddings remain in the database. It has been marked inactive (it is not returned by normal searches), but **it can still be retrieved by its identifier** using the CLI `get` command or the MCP `get_document` tool, for example to compare historical content. The MCP `document_history` tool lets you retrieve the identifiers of retained revisions first.

```bash
mdocs_local search --source homelab --version 1.0 --mode keyword -- "applications"
mdocs_local search --source homelab --version 1.0 --mode keyword -- "workloads"
```

The first result should be empty (`returned: 0`), while the second should find `storage.txt` with `revision: 2`. An empty CLI search returns valid JSON and exit code 3; this indicates no matches, not an index failure.

Save the active revision ID for use in Inspector:

```bash
NEW_STORAGE_ID=$(mdocs_local search --source homelab --version 1.0 \
  --mode keyword --limit 1 -- "workloads" | jq -r '.results[0].doc_id')

mdocs_local get "$STORAGE_ID" --max-chunks 1
mdocs_local get "$NEW_STORAGE_ID" --max-chunks 1
```

Compare the `active` and `revision` fields and the content. mdocs 0.1.0 does not automatically remove old revisions (prune). Do not attempt to delete revision history manually through SQL on the basis of this tutorial.

### 8.3. Removing a document from a source and synchronizing

Instead of permanently deleting the file, temporarily move it outside the scanned directory:

```bash
mv "$TEST_DIR/docs/vyos.md" "$TEST_DIR/vyos.md.saved"
mdocs_local index /docs --source homelab --version 1.0 --sync
mdocs_local search --source homelab --version 1.0 --mode keyword -- "firewall"
```

`--sync` additionally marks documents missing from a complete local source scan as inactive. Expect `removed: 1`, `unchanged: 1`, and no matches for firewall.

**Note:**

- The deactivation scope covers the entire `source` and `version` combination, not just the subdirectory specified in the command.
- Use `--sync` when scanning a complete, dedicated source.
- Do not index a single file with `--sync` in a namespace that also contains other documents you do not intend to deactivate.
- If the scan fails, synchronization does not deactivate missing documents.
- In mdocs 0.1.0, remote web and Sphinx sources are not synchronized by removing missing entries.

Restore the file:

```bash
mv "$TEST_DIR/vyos.md.saved" "$TEST_DIR/docs/vyos.md"
mdocs_local index /docs --source homelab --version 1.0 --sync
mdocs_local search --source homelab --version 1.0 --mode keyword -- "firewall"
```

Expect `added: 1`, `unchanged: 1`, `removed: 0`. If the file content is identical to its latest revision, that revision will be reactivated with the same identifier and revision number, without adding another copy of its chunks. This behavior was observed during the vyos.md test.

### 8.4. Two version values side by side

```bash
mdocs_local index /docs/storage.txt --source homelab --version 2.0

mdocs_local search --source homelab --mode keyword -- "workloads"
mdocs_local search --source homelab --version 1.0 --mode keyword -- "workloads"
mdocs_local search --source homelab --version 2.0 --mode keyword -- "workloads"
```

The first search should return two results (1.0 and 2.0), and each of the remaining searches should return one. The document with `version: "1.0"` remains active at revision 2; the document with `version: "2.0"` has its own history starting at revision 1.

A document's logical identity is the combination `source + uri + version`. Versions are independent of one another. To select a particular snapshot, the administrator must use the corresponding `version` value. Indexing the next version does not remove the previous one or create an atomic snapshot of the entire namespace.

## 9. Semantic search and reranking

This stage is optional. If you have no model services available, [skip to section 10](#10-backup-and-fts5-rebuild).

### 9.1. What do embeddings and reranking add?

BM25 scores word matches, while an embedding represents text as a numerical vector. Semantic search compares the query vector with the vectors of previously stored chunks. This makes it possible to find passages describing similar concepts even without matching words literally.

In mdocs 0.1.0, the embedding model receives the title, heading, and chunk content. Vectors are normalized and stored as 32-bit numbers in SQLite. During search, the program generates an embedding for the query itself and calculates cosine similarity to active chunk vectors associated with the same model. RRF (Reciprocal Rank Fusion) combines BM25 and vector rankings based on the candidates' positions. An optional reranker reevaluates a selected group of candidates against the query.

```mermaid
flowchart LR
    Q["Query"] --> K["BM25<br/>FTS5"]
    Q --> E["Embedding model<br/>query vector"]
    DB[("SQLite<br/>chunk vectors")] --> V["Cosine<br/>similarity"]
    E --> V
    K --> R["RRF<br/>rank fusion"]
    V --> R
    R --> T["Reranker<br/>(optional)"]
    T --> O["Results"]
    R -->|Without reranker| O
```

Importantly, stored vectors alone are not sufficient for semantic search without an available model. The new query must first be embedded. The services do not need internet access; they can run on a local network or on the same host if reachable from the container.

### 9.2. Endpoint configuration and authentication

In our tests, the models were available through LiteLLM:

| Function | Protocol | Tested model |
| --- | --- | --- |
| Embedding | OpenAI-compatible `/v1/embeddings` | `Qwen3-Embedding-0.6b` (1024 dimensions) |
| Rerank | Cohere-compatible reranking | `Qwen3-Reranker-4b` |

Replace the example hostname below with the actual address of your services. Model names must match the aliases exposed by the gateway, even if their capitalization differs from the values in the sample TOML file.

```bash
export API_BASE="https://models.example.internal"
export MDOCS_EMBEDDING_URL="$API_BASE/v1/embeddings"
export MDOCS_EMBEDDING_MODEL="Qwen3-Embedding-0.6b"
export MDOCS_RERANK_URL="$API_BASE/rerank"
export MDOCS_RERANK_MODEL="Qwen3-Reranker-4b"
export MDOCS_SEMANTIC=true
export MDOCS_RERANK=false

read -rsp 'Model services API key: ' MDOCS_API_KEY
printf '\n'
export MDOCS_API_KEY
```

The `read -rsp` command reads the key without displaying the characters entered or saving the key value in shell command history. Only the `read` command itself remains in the history, not its input. An empty key is acceptable only if your own trusted service does not require one. Do not include an actual key in repository files, logs, or screenshots. Do not use `set -x` during this procedure.

If the endpoint uses a private CA, prepare a directory containing trusted certificates in PEM format, readable by the container user. Mount the entire dedicated directory under `/certs` in read-only mode. The `MDOCS_CA_BUNDLE` variable points to a specific file inside that directory.

```bash
# For infrastructure using an internal CA:
export MDOCS_CA_BUNDLE=/certs/ca-bundle.crt
CA_ARGS=(-v "$HOME/certs:/certs:ro,z" -e MDOCS_CA_BUNDLE)
```

The `$HOME/certs` path and `ca-bundle.crt` filename are examples. You may use any directory and filename, such as `/certs/company-ca.pem`, provided that `MDOCS_CA_BUNDLE` is configured accordingly. The file must contain trusted CA certificates in PEM format, not private keys. Do not mount a directory containing unnecessary secrets.

**How mdocs uses a custom bundle:** mdocs 0.1.0 passes the specified file to `ssl.create_default_context(cafile=...)`. This means that trust in this TLS context is based on the certificates in that file rather than automatically adding them to the default trust store. However, mdocs does not overwrite the system CA file inside the container.

- If all HTTPS endpoints in use rely exclusively on your trusted internal CA and present valid certificate chains, a file containing just that CA certificate may suffice.
- If mdocs must also access public HTTPS services, such as online documentation, prepare a bundle that includes the required public CAs as well as your internal CA. The same setting applies to the HTTP client used for retrieving web pages, Tika, embeddings, and reranking.
- If the default trusted certificate store is sufficient, run `CA_ARGS=()` and `unset MDOCS_CA_BUNDLE` instead of the commands above.

In the event of a certificate error, do not use `curl -k` or disable TLS verification. See [the Python 3.12 documentation for ssl.create_default_context](https://docs.python.org/3.12/library/ssl.html#ssl.create_default_context).

Environment values set on the host must be explicitly passed into the container. Define another Bash function:

```bash
mdocs_model() {
  podman run --rm \
    -v "$TEST_DIR/data:/data:z" \
    -v "$TEST_DIR/docs:/docs:ro,z" \
    -e MDOCS_API_KEY \
    -e MDOCS_EMBEDDING_URL -e MDOCS_EMBEDDING_MODEL \
    -e MDOCS_RERANK_URL -e MDOCS_RERANK_MODEL \
    -e MDOCS_SEMANTIC -e MDOCS_RERANK \
    "${CA_ARGS[@]}" \
    "$MDOCS_IMAGE" "$@"
}

mdocs_model config show
```

Verify that `semantic` is true, `rerank` is false, model names and addresses match your configuration, and a non-empty `api_key` is masked. A custom bundle should have a path visible **inside** the container. These settings apply to function calls and do not overwrite the TOML file. Changing the host environment does not automatically change the environment of an already running container.

### 9.3. TLS and API diagnostics before running mdocs

For a typical LiteLLM gateway, check the model-list endpoint and a single embedding from the same container environment. This example uses the `mdocs-tools` image containing curl and jq. Run it only if your gateway exposes these endpoints. Adjust the CA options to match your earlier choice.

```bash
podman run --rm -e API_BASE -e MDOCS_API_KEY -e MDOCS_EMBEDDING_MODEL \
  "${CA_ARGS[@]}" --entrypoint /bin/bash localhost/mdocs-tools:0.1.0 \
  -c 'set -e -o pipefail
      ca=()
      if [ -n "${MDOCS_CA_BUNDLE:-}" ]; then
        ca=(--cacert "$MDOCS_CA_BUNDLE")
      fi
      curl -fsS --max-time 30 "${ca[@]}" \
        -H "Authorization: Bearer $MDOCS_API_KEY" \
        "$API_BASE/v1/models" | jq -r ".data[].id"
      jq -nc --arg model "$MDOCS_EMBEDDING_MODEL" \
        "{model:\$model,input:[\"test embedding\"]}" | \
        curl -fsS --max-time 60 "${ca[@]}" \
        -H "Authorization: Bearer $MDOCS_API_KEY" \
        -H "Content-Type: application/json" -d @- \
        "$API_BASE/v1/embeddings" | \
        jq "{model,count:(.data|length),dimensions:(.data[0].embedding|length)}"'
```

In our tests, an untrusted certificate initially caused an SSL error. After mounting the CA bundle, the request without a key returned HTTP 401; this meant that TLS verification succeeded and the HTTP service was reachable, but authorization was missing. With a valid key, the model list contained both aliases, and the embedding response was:

```json
{
  "model": "Qwen3-Embedding-0.6b",
  "count": 1,
  "dimensions": 1024
}
```

A different model may have a different vector size. The number of results should match the number of input texts.

### 9.4. Generating embeddings — backfill

```bash
mdocs_model embed
mdocs_model db stats
mdocs_model embed
```

The `embed` command finds active chunks for which no vectors associated with the configured endpoint and model exist yet. It processes them in batches of `embedding_batch` (16 by default). Expect a positive `embeddings_created` value on the first run and zero on the second, provided the database and model have not changed.

The actual test created 360 embeddings, and the next invocation returned 0. This count is not a requirement of the tutorial; it depends on the number of active chunks.

Setting `MDOCS_EMBEDDING_MODEL` or `MDOCS_SEMANTIC=true` alone does not automatically generate vectors during a regular `index` operation. Run `embed` after indexing or add the `--embed` option to the indexing command.

### 9.5. Comparing keyword and hybrid search

```bash
mdocs_local search --source homelab --version 1.0 --mode keyword \
  --limit 3 -- "resilience against simultaneous drive failures"

mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --limit 3 -- "resilience against simultaneous drive failures"
```

The query concerns resilience against multiple drive failures. The text in storage.txt contains the technical term RAIDZ2 but none of the query words. In the test, BM25 returned an empty list, whereas hybrid search found the relevant document and ranked it first with `method: "rrf"`.

`--mode hybrid` forces an attempt at hybrid search regardless of the `semantic` setting. `--mode auto` follows the server configuration. `--mode keyword` skips both query embedding and reranking.

Semantic results may include weakly related chunks, especially in a small database. mdocs 0.1.0 has no minimum relevance threshold; the mere presence of a result does not prove that the document contains the answer.

### 9.6. Reranking

Optionally check the endpoint itself before testing mdocs. In some environments, the embedding model works correctly, but the reranking endpoint has a different path, requires a different alias, or is not exposed by the gateway.

```bash
podman run --rm -e MDOCS_API_KEY -e MDOCS_RERANK_URL -e MDOCS_RERANK_MODEL \
  "${CA_ARGS[@]}" --entrypoint /bin/bash localhost/mdocs-tools:0.1.0 \
  -c 'set -e -o pipefail
      ca=()
      if [ -n "${MDOCS_CA_BUNDLE:-}" ]; then
        ca=(--cacert "$MDOCS_CA_BUNDLE")
      fi
      jq -nc --arg model "$MDOCS_RERANK_MODEL" \
        "{model:\$model,query:\"disk failure resilience\",documents:[\"Network firewall rules\",\"RAIDZ2 redundancy protects against disk failures\",\"Linux presentation\"],top_n:3}" | \
        curl -fsS --max-time 60 "${ca[@]}" \
        -H "Authorization: Bearer $MDOCS_API_KEY" \
        -H "Content-Type: application/json" -d @- "$MDOCS_RERANK_URL" | \
        jq ".results"'
```

Expect a list of items with `index` (the zero-based position of a document in the submitted array) and `relevance_score`. The text about RAIDZ2, at index 1, should be the most relevant. In the independent reranking endpoint test, the model ranked the document at index 1 first with a score of approximately 0.471; the others received much lower scores. The exact score depends on the content and model.

Enable reranking in the active session and repeat the earlier mdocs query:

```bash
export MDOCS_RERANK=true

mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --limit 3 -- "resilience against simultaneous drive failures"
```

Expect `method: "rrf+rerank"`. In the actual test, storage.txt remained in first place while the positions and scores of the other candidates changed.

The reranker evaluates candidates selected in an earlier stage; it does not search the entire database. `candidate_k` controls the candidate list size, which defaults to 40 (and is at least as large as the result limit). After reranking, returned results carry the model's `relevance_score`, not their original RRF scores. Do not compare BM25, RRF, and rerank scores numerically as though they were the same metric.

Reranking does not require regenerating embeddings. It can also rank BM25 candidates if semantic retrieval is unavailable and reranking is enabled in the configuration.

### 9.7. Fallback mechanisms

Do not stop shared model services. Simulate an outage of each endpoint only for the test invocation, by specifying a closed loopback port **inside a new container**.

```bash
# Both embedding and reranking services unavailable.
mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --embedding-endpoint http://127.0.0.1:1/embeddings \
  --rerank-endpoint http://127.0.0.1:1/rerank -- "RAIDZ2"

# Embedding available, reranker unavailable.
mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --rerank-endpoint http://127.0.0.1:1/rerank \
  -- "resilience against simultaneous drive failures"

# Embedding unavailable, reranker available, and a BM25 match.
mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --embedding-endpoint http://127.0.0.1:1/embeddings -- "RAIDZ2"
```

The `--embedding-endpoint` and `--rerank-endpoint` options override service addresses for a specific CLI invocation. They do not persist configuration changes. MCP tools enforce additional restrictions on permitted overrides (section 11).

| Conditions | Expected method |
| --- | --- |
| Vector matches, both services available | `rrf+rerank` |
| Vector matches, reranker unavailable | `rrf` |
| Embedding unavailable, BM25 has matches, reranker available | `bm25+rerank` |
| Both services unavailable, BM25 has matches | `bm25` |

Messages confirmed in testing included `Semantic retrieval unavailable (ConnectError); using BM25` and `Reranking unavailable (ConnectError); preserving rrf order`. When testing an embedding service failure, choose a word that actually occurs in the index. Otherwise, an empty list may correctly be returned after fallback.

### 9.8. Incremental embeddings for a new revision

```bash
printf 'ZFS snapshots provide point-in-time filesystem recovery.\n' \
  > "$TEST_DIR/docs/snapshot.txt"
chmod 644 "$TEST_DIR/docs/snapshot.txt"

mdocs_model index /docs/snapshot.txt --source embedding-index-test \
  --version 1.0 --embed

printf '\nZFS replication transfers snapshots to another storage system.\n' \
  >> "$TEST_DIR/docs/snapshot.txt"

mdocs_model index /docs/snapshot.txt --source embedding-index-test \
  --version 1.0 --embed
```

`--embed` runs backfill after indexing. You will receive two JSON objects: the indexing report, followed by the `embeddings_created` report. Backfill covers **all active chunks missing embeddings for this model in the current database**, not just the source that was indexed.

Assuming the previous backfill was complete, the first invocation creates one document and one embedding, and the second creates one new revision and one embedding. The old revision and its vector are retained. These results were confirmed in the actual tests.

### 9.9. What to do after changing the embedding model

mdocs 0.1.0 identifies a model by the pair `embedding_url` and `embedding_model`. If you change the model or endpoint, generate vectors for active chunks using `mdocs_model embed` with the new configuration. **You do not need to download and index the documentation again.**

Do not replace model weights under the same alias and address, because mdocs will not detect the change and may continue using old vectors. Use a distinct model name or URL, then run backfill. Equal vector dimensions do not guarantee compatible vector spaces. Previous embeddings remain in the database. Changing only the reranker does not require recalculating vectors.

## 10. Backup and FTS5 rebuild

### 10.1. SQLite database backup

```bash
mdocs_local db backup /data/mdocs-backup-test.sqlite3
mdocs_local db stats

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db stats
```

`db backup` creates a consistent copy using the SQLite backup mechanism. It can run while the server is active. The destination path must be new; the command does not overwrite an existing backup. Do not copy just the main file of a running database in WAL mode.

`MDOCS_DB_PATH` selects an alternative database for a specific container. In the absence of concurrent updates, both databases should have identical counters. In the original test, these were:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

The numbers above reflect the original database, not a required result for this tutorial. The revision count includes active and inactive revisions, and the embedding count also depends on the model and retained history.

### 10.2. Checking the backup and rebuilding the index

```bash
podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db rebuild

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"
```

Expected message: `FTS5 rebuilt`. Search results before and after the rebuild should be equivalent for a consistent backup. In the test, they were identical.

When should you use `db rebuild`?

- When the full-text index has a confirmed inconsistency with the contents of the chunks table.
- When a specific migration or data repair requires rebuilding the index.
- For diagnostic purposes on a copy of the database, after ruling out issues such as an incorrect database file, an incorrect filter, or inactive revisions.

Do not run it routinely after `index`, `--sync`, `embed`, a change of embedding model, or a successful backup. SQLite triggers update FTS5 when the chunks table changes. Rebuilding does not remove old revisions or recalculate embeddings. Back up your data first; restoring a full backup is covered in [Database administration](DATABASE.md).

## 11. MCP Inspector tests — STDIO

So far, all operations have been performed through the CLI. We will now run mdocs as an MCP server whose tools are called by Inspector. We are using the same database, so no additional indexing is required.

### 11.1. Starting Inspector

Use a regular session of the user who built the rootless image. If you are logged in as root, first switch to the appropriate user session (for example, `sudo -iu mcp` if that is the name of your Podman account). Do not run the command from /root using only `sudo -u`: the process may not have access to the working directory, and `$HOME` may expand to /root before switching users.

```bash
cd "$HOME"
export TEST_DIR="$HOME/mdocs-tutorial"
export MDOCS_IMAGE=localhost/mdocs:0.1.0

npx -y @modelcontextprotocol/inspector@latest \
  podman run --rm -i --name mdocs-inspector \
  --network none -v "$TEST_DIR/data:/data:z" \
  "$MDOCS_IMAGE" serve --transport stdio
```

This command requires Node.js and access to the Inspector package through npm if it is not cached locally. The tests used the release available as `@latest`; its UI may change. In environments where reproducibility is important, pin a tested package version.

- `serve` — starts the MCP server.
- `--transport stdio` — uses the MCP protocol over the process's standard input and output.
- Podman `-i` — keeps stdin open; do not add `-t` with STDIO because a pseudo-TTY can interfere with JSON-RPC communication.
- `--name mdocs-inspector` — assigns a container name for easier diagnostics.
- `--network none` — keyword search does not need network access.

Open the Inspector address displayed by npx in a local browser. If the host is remote, you can use a remote desktop/VNC session on that host. Do not expose Inspector ports or its access token to the internet. Connect to the server (Connect), open the Tools tab, and display the tool list.

mdocs 0.1.0 provides the following tools: `list_sources`, `search_docs`, `get_document`, and `document_history`. You should see successful initialize, notifications/initialized, and tools/list messages in the protocol. There is no tool for modifying the database through MCP.

### 11.2. list_sources — listing namespaces

Example arguments:

```json
{"offset": 0, "limit": 30}
```

`offset` is the number of entries to skip from the beginning of the list, and `limit` is the maximum number of entries returned. Expect a `sources` list containing the name, version, and active document count, including homelab 1.0 and homelab 2.0. `next_offset: null` means there is no further page.

### 11.3. search_docs — searching

If you completed the Sphinx stage:

```json
{
  "query": "PurePath.joinpath",
  "source": "python-sphinx-test",
  "version": "3.13",
  "mode": "keyword",
  "limit": 3
}
```

You can also use the query `RAIDZ2` with source homelab and version 1.0. In Inspector, leave the remaining optional parameters empty/null. The most relevant results contain URIs that let you refer to the source.

The CLI and MCP use the same search library. BM25 scores may differ at different points in testing because the full FTS5 corpus changes. In the JSON-RPC protocol, a tool response may contain both `content` (the textual representation) and `structuredContent` (the JSON structure). These are not two separate results.

### 11.4. get_document — retrieving a document

Select a document's `doc_id` from the previous result. Enter it in the Inspector form (not `chunk_id`):

```json
{"doc_id": 58, "offset": 0, "char_offset": 0, "max_chunks": 1}
```

ID 58 is an example from the original database and referred to the PurePath.joinpath method. Replace it with an identifier from your own database. Retrieval should return metadata and the selected chunk's content, along with `isError: false`. Remember to use `next_offset` and `next_char_offset` from the response when paginating.

### 11.5. document_history — revision history

Use the current storage.txt revision ID from section 8.2. In the test, this was doc_id 91:

```json
{"doc_id": 91, "limit": 20, "offset": 0}
```

![MCP Inspector: document_history](images/tutorial/mcp-document-history.webp)

*Actual STDIO test: revision 2 is active, revision 1 is inactive. Both are stored in the database.*

Select the ID of an inactive revision from the history list and call `get_document`. This confirms that inactive content can still be retrieved by its identifier, even though it does not appear in normal searches.

![MCP Inspector: get_document for an inactive revision](images/tutorial/mcp-inactive-revision.webp)

*Actual STDIO test: retrieving revision 1 (active: 0) by its identifier.*

### 11.6. Controlled errors

**Nonexistent document.** Select `get_document` and enter a large, nonexistent identifier, for example 9999999. Expect `isError: true` and the message `document 9999999 not found`. The MCP session should remain operational.

**Unapproved endpoint.** In `search_docs`, try:

```json
{
  "query": "RAIDZ2",
  "source": "homelab",
  "version": "1.0",
  "mode": "hybrid",
  "limit": 3,
  "embedding_endpoint": "http://127.0.0.1:1/embeddings"
}
```

With the default empty allowlist and an address different from the configured endpoint, the expected result is:

```json
{
  "content": [
    {
      "type": "text",
      "text": "Error executing tool search_docs: endpoint override is not approved by the administrator"
    }
  ],
  "isError": true
}
```

The server rejects the override before sending a request. This is not a network fallback. The administrator can specify approved additional addresses through `allowed_embedding_urls` and `allowed_rerank_urls`. Do not add arbitrary hosts to the allowlist just to make the error test pass.

### 11.7. Optional STDIO test with embeddings and reranking

Disconnect the offline server in Inspector and stop the previous npx instance to avoid running two containers with the same name. In the terminal used for section 9, check that all variables are exported and `CA_ARGS` is defined. Enable reranking:

```bash
export MDOCS_SEMANTIC=true
export MDOCS_RERANK=true

npx -y @modelcontextprotocol/inspector@latest \
  podman run --rm -i --name mdocs-inspector \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_API_KEY \
  -e MDOCS_EMBEDDING_URL -e MDOCS_EMBEDDING_MODEL \
  -e MDOCS_RERANK_URL -e MDOCS_RERANK_MODEL \
  -e MDOCS_SEMANTIC -e MDOCS_RERANK \
  "${CA_ARGS[@]}" \
  "$MDOCS_IMAGE" serve --transport stdio
```

There is no `--network none` here. The server process must be able to reach the model service. Do not put the token directly into arguments or Inspector screenshots. If Inspector starts a child process without the required variables, check its environment forwarding settings: an empty variable may override the value from your shell. If necessary, configure the environment of the launched process through Inspector's environment form or launch mechanism. Do not disclose secrets.

Once connected to the current container, verify the configuration from a second session:

```bash
podman exec mdocs-inspector mdocs config show
```

Check that the key is masked, the model aliases are correct, and `ca_bundle`, `semantic: true`, and `rerank: true` are set as intended. `podman exec` does not change the configuration of an existing server. If values are incorrect, disconnect, correct the launch parameters, and start a new process.

```json
{
  "query": "resilience against simultaneous drive failures",
  "source": "homelab",
  "version": "1.0",
  "mode": "hybrid",
  "limit": 10
}
```

![MCP Inspector: hybrid search with reranking](images/tutorial/mcp-hybrid-rerank.webp)

*Actual STDIO test: a result with method rrf+rerank and storage.txt ranked first.*

If providing only `query` (leaving the other fields at their defaults) produces `rrf+rerank`, the `auto` configuration is working. Without source and version filters, the entire database is searched, so a different document may rank first. An empty semantic query response does not necessarily indicate an MCP error: check service configuration, embedding availability, fallback messages, and filters.

## 12. MCP Inspector tests — Streamable HTTP

In this mode, Inspector connects to a running HTTP endpoint. We will first perform a direct local test, independently of ToolHive and LiteLLM as an MCP gateway.

### 12.1. Starting the server

Run the following in a terminal:

```bash
podman run --rm --name mdocs-http-test \
  -p 127.0.0.1:18087:8080 \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_SEMANTIC=false -e MDOCS_RERANK=false \
  "$MDOCS_IMAGE" serve --transport streamable-http \
  --host 0.0.0.0 --port 8080
```

| Option | Meaning |
| --- | --- |
| `--transport streamable-http` | MCP server over HTTP, with the `/mcp` endpoint. |
| `--host 0.0.0.0` | Listen on the container's network interfaces. |
| `--port 8080` | Server process port inside the container. |
| `-p 127.0.0.1:18087:8080` (Podman) | Publish the port only on the host's localhost interface; the client uses port 18087. |

The server should report that Uvicorn has started on port 8080. We do not publish it on every host interface because the direct mdocs 0.1.0 endpoint does not provide built-in authentication. Access from other hosts requires separately designed access controls. Default DNS rebinding protection permits local hostnames and addresses; custom hosts and origins require appropriate configuration rather than disabling protection.

### 12.2. Connecting and searching

Leave the server running in the first terminal. Start Inspector independently in a second terminal:

```bash
npx -y @modelcontextprotocol/inspector@latest
```

In Inspector's connection settings, select Streamable HTTP transport and the address:

```text
http://127.0.0.1:18087/mcp
```

Connect and display Tools. If you cannot add a new server while an STDIO connection exists, disconnect the previous connection or start a new Inspector instance without the STDIO startup command.

In `search_docs`, enter:

```json
{
  "query": "raidz2",
  "source": "homelab",
  "version": "1.0",
  "mode": "keyword",
  "limit": 3
}
```

![MCP Inspector: searching over Streamable HTTP](images/tutorial/mcp-http-keyword.webp)

*Actual HTTP test: successful match for storage.txt, revision 2, method bm25.*

The container logs show `POST /mcp HTTP/1.1` and status code 200 for a successful call. Notifications may return 202. HTTP 200 alone indicates a successful HTTP exchange; also inspect the JSON-RPC response, including `isError`.

### 12.3. A simple test without a browser

mdocs 0.1.0 provides stateless Streamable HTTP with JSON responses. The following call tests the tool itself; it does not replace a full MCP client performing protocol negotiation:

```bash
curl -fsS -X POST http://127.0.0.1:18087/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_docs","arguments":{"query":"RAIDZ2","source":"homelab","version":"1.0","mode":"keyword","limit":1}}}' \
  | jq '.result.structuredContent'
```

The server should return a chunk from storage.txt. You can also test the running endpoint while indexing a new document in a separate session (see the Quick Start in the [README](../README.md)). There is no need to restart the server after updating documentation in the shared database.

### 12.4. Finishing the tests

After testing, disconnect Inspector and stop its process and the HTTP server (Ctrl+C in the corresponding terminals or `podman stop mdocs-http-test` from a second session). Data remains in the test directory. In the model-testing terminal, you can remove the key variable using `unset MDOCS_API_KEY`; this does not remove the secret from other running processes.

Direct HTTP tests confirmed initialization, tool listing, and keyword search. Semantic search and reranking were verified through CLI and STDIO. Successful local tests do not yet confirm integration through ToolHive or LiteLLM, or a production configuration.

## 13. Summary

Checklist to complete after running your own tests:

- [ ] Image and version 0.1.0, configuration, and empty database work.
- [ ] TXT/Markdown: two documents, four chunks, offline search and retrieval.
- [ ] SQLite: tables and metadata can be read from the container.
- [ ] Web: one page, retrieval of a selected chunk.
- [ ] Sphinx Inventory: page and symbol indexing within the allowed scope.
- [ ] Archives: ZIP and TAR.GZ each index two documents.
- [ ] Tika (optional): PDF, DOCX, XLSX, and PPTX, plus a controlled connection failure.
- [ ] Revisions: reindexing without changes, update, history, synchronization, and restoration.
- [ ] Version: parallel values `1.0` and `2.0`, and filtering.
- [ ] Embeddings (optional): initial backfill, repeat backfill returning 0, hybrid search, and incremental embedding.
- [ ] Reranking (optional): rrf+rerank and fallback.
- [ ] Backup: matching statistics, search on the backup copy, and FTS5 rebuild.
- [ ] MCP Inspector STDIO: all four tools and controlled errors.
- [ ] MCP Inspector Streamable HTTP: connection and keyword query.

Further details and next steps:

- [CLI reference](CLI-REFERENCE.md) — complete list of commands and options.
- [Configuration](CONFIGURATION.md) — TOML settings and environment variables.
- [Architecture](ARCHITECTURE.md) and [Database](DATABASE.md) — implementation details.
- [MCP reference](MCP-REFERENCE.md) — tool parameters, response format, and transports.
- [Deployment](DEPLOYMENT.md) — running the server beyond the local test environment.
- [Troubleshooting](TROUBLESHOOTING.md) — diagnostics.
- [Validation](VALIDATION.md) — actual scope of version 0.1.0 verification.
- [Roadmap](ROADMAP.md) — limitations and planned extensions.
