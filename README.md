![mdocs — documentation MCP server](docs/images/mdocs-banner.png)

**English** | [Polski](README_pl.md)

# Universal MCP server for documentation

**mdocs** is a standalone, self-hosted Model Context Protocol (MCP) server designed to index, search and provide documentation to AI agents and other MCP clients.

## About the project

Technical documentation is often scattered across websites, files, archives and different software versions. mdocs brings it together in a single SQLite index and organizes it into logical namespaces. An MCP client can find a relevant passage, read a document or inspect its history without having to process the entire documentation corpus for every query.

mdocs is not a language model and does not generate answers itself. It provides organized source material that an AI agent can use to formulate an answer. The program can also be used independently of MCP through its command-line interface (CLI).

## Key Features

### Documentation processing

- Index local files, directories, websites, archives and Sphinx documentation.
- Optional Apache Tika integration to extract content from PDF, Office and other binary document formats.
- Automatic document splitting into chunks, preserving recognized headings and section context.
- Organize documentation into namespaces and filter it using arbitrary version labels.
- Revision history, content change detection and incremental updates without reprocessing the entire database.
- Synchronize local sources with the index while retaining document history.
- Update the index while the MCP server is running, without restarting it.

### Search and integration

- SQLite FTS5 full-text search with BM25 ranking.
- Optional semantic search, hybrid search and reranking.
- Automatically backfill missing embeddings when indexing with the `--embed` option, or separately with the `embed` command.
- Fallback to available search methods when query processing services fail.
- Provide documentation through MCP using STDIO and Streamable HTTP transports.
- Results include document identifiers, source URIs, versions, revisions and the search method used.
- SQLite as a shared store for documents, metadata, the FTS5 index and embeddings — no separate vector database required.

### Security and privacy

- Self-hosted installation; basic local text file indexing and search work without internet access, an external account or an AI model.
- MCP tools provide read operations. Indexing, updates and database administration remain available through the CLI.
- The administrator approves additional embedding and reranking endpoints that MCP clients may specify.
- Authentication for model services and support for private certificate authorities (CAs), without disabling TLS verification.
- Limits on download size, extracted archive content size and archive member count; validation of paths within archives.
- A bounded web crawler operating within permitted hosts and URL paths.
- Consistent SQLite backups while the server is running.

**Security boundaries:** a namespace (`source`) is an organizational filter, not an access control mechanism. An inactive revision remains accessible by its identifier for as long as it is retained in the database. The direct HTTP endpoint in mdocs 0.1.1 does not provide user authentication: do not expose it publicly without an appropriate access control layer. Optional embedding services receive text to be converted into vectors (including queries), while the reranking service receives the query and the contents of the chunks being evaluated. Apache Tika receives the contents of documents requiring extraction. These services should run in a trusted environment.

## Architecture

```mermaid
flowchart LR
    A["Sources<br/>Files · directories<br/>Web · Sphinx<br/>Archives"]
    B["mdocs index (CLI)<br/>Text · HTML · Tika"]
    C[("SQLite<br/>Documents · revisions<br/>Chunks · FTS5<br/>Embeddings (opt.)")]
    D["Search<br/>BM25 · Vectors<br/>RRF · Reranking"]
    E["CLI<br/>mdocs search"]
    F["MCP: mdocs serve<br/>STDIO / Streamable HTTP<br/>MCP clients / AI"]
    A --> B --> C --> D
    D --> E
    D --> F
```

The indexing layer and the MCP server use the same library and SQLite database. This allows documentation to be updated independently through the CLI while its current state remains available to AI agents.

Embeddings are stored in SQLite as BLOB vectors. Vector computation and optional reranking can be handled by separate services, independently of the language model used by the agent.

See also: [Program architecture](docs/ARCHITECTURE.md) and [Database](docs/DATABASE.md).

## Supported documentation sources

| Category | Example formats or sources | Mechanism | Verification in 0.1.1 |
| --- | --- | --- | --- |
| Text documents | TXT, Markdown, RST, AsciiDoc | Native text reading | TXT, Markdown |
| Text-based data and source code | CSV, TSV, JSON, YAML, XML, TOML, Python, Shell, Terraform and others | Native text reading | Supported by the implementation; not every format has been tested separately |
| HTML documentation | HTML/XHTML files, websites and subpages | Trafilatura and lxml | Single web page |
| Sphinx documentation | `objects.inv` (inventory v2), pages and anchored sections | Inventory parser and HTML extraction | Python 3.13 documentation |
| Archives | ZIP, TAR, TAR.GZ, TAR.BZ2, TAR.XZ | Native processing without extraction to disk | ZIP, TAR.GZ |
| Office documents | DOC/DOCX, XLS/XLSX, PPT/PPTX, ODF | Apache Tika-compatible endpoint | DOCX, XLSX, PPTX |
| Other documents | PDF, RTF, EPUB, EML, MSG, CHM | Apache Tika-compatible endpoint | PDF |

For text files, mdocs indexes their contents. It does not automatically interpret the structure of every format, such as JSON schemas or spreadsheet formulas.

Binary document support depends on the parsers available on the Tika server. Scanned documents may require additional OCR configuration. The crawler does not execute JavaScript or bypass website access controls. Sphinx Inventory entries are not a complete copy of the documentation — they contain information about objects and addresses that mdocs uses to retrieve content within configured limits.

## Data model and namespaces

A single mdocs instance can store documentation for multiple projects, systems or organizations in one SQLite database. Namespaces provide logical grouping.

| Concept | Meaning |
| --- | --- |
| **Source (namespace)** | A documentation namespace. The `--source` value assigns a document to a particular group, such as `python`, `networking` or `internal-manuals`. |
| **Version** | An additional, optional text label (`--version`). It can be any string up to 128 characters, such as `3.13`, `stable`, `snapshot-2026-01` or `production`. It allows filtering subsets of documentation labeled by the administrator. |
| **Document** | Indexed content with a `doc_id` identifier, source URI and metadata. |
| **Revision** | An automatically assigned document revision number that increases when its indexed content changes. |
| **Chunk** | A portion of a document used as a unit of search. It can contain a heading, paragraphs or part of a longer section. |
| **Embedding** | An optional vector representation of a chunk, used for semantic similarity search. |
| **Active** | Revision status: `1` means active and `0` means inactive. |

The `version` label is not interpreted as a number and does not follow Semantic Versioning rules. It is compared as text and does not automatically identify the latest version. It can identify a particular documentation snapshot if the administrator organizes the source in this way; mdocs does not create atomic snapshots of an entire source based on this label.

Revision history is maintained separately for each combination of `source`, `uri` and `version`. Regular search returns only active revisions, while revision history remains accessible through the MCP tools.

## Searching documentation

### Full-text search (keyword)

SQLite FTS5 indexes chunk contents, titles and headings. The BM25 algorithm ranks results based on matches to the query terms. It requires neither AI services nor network access. This is the default search method in the basic mdocs configuration.

### Semantic search

An embedding model converts text into vectors. mdocs generates documentation embeddings during backfill and stores them in SQLite. At query time, the same model generates a query vector, which is compared with the stored vectors of active chunks using cosine similarity.

This makes it possible to find passages with similar meaning even when they do not contain exactly the same words. This feature requires access to a configured OpenAI API-compatible embedding endpoint. The endpoint can be hosted on the local network.

### Hybrid search (hybrid)

Hybrid search combines BM25 and semantic rankings using Reciprocal Rank Fusion (RRF). If one method returns no candidates, the available ranking can still be used.

### Reranking

A reranker reassesses the relevance of candidate chunks to the query and reorders the results. It is optional and requires a Cohere API-compatible reranking endpoint.

| Query mode | Behavior |
| --- | --- |
| `keyword` | Local BM25 only, without requests to model endpoints. |
| `hybrid` | Forces an attempt at hybrid search, with optional reranking depending on the configuration. |
| `auto` | Uses the `MDOCS_SEMANTIC` and `MDOCS_RERANK` configuration settings. |

### Fallback mechanisms

| Service availability with hybrid search and reranking enabled | Result method |
| --- | --- |
| Both services are available and vector matches are found | `rrf+rerank` |
| The embedding service is available, but the reranker is unavailable | `rrf` |
| The embedding service is unavailable, the reranker is available and BM25 returns candidates | `bm25+rerank` |
| Both services are unavailable | `bm25` |

Losing connectivity to a model does not mean losing access to the local index, but a purely semantic query may find no matches after falling back to BM25. The `score` values depend on the method used and do not represent the probability that an answer is correct.

**Changing the embedding model:** mdocs identifies embeddings by their endpoint URL and model name. When changing the actual model, use a new alias and run `mdocs embed` to generate new vectors for active chunks. Reindexing the documentation is unnecessary. Replacing model weights under an unchanged alias will not be detected automatically; vectors from different models may be incompatible even when they have the same number of dimensions. Changing only the reranker does not require rebuilding the database.

## Requirements and installation

### Basic requirements

- Podman or Docker to build and run the container image.
- A persistent directory or volume for the database and configuration.
- For the Quick Start example: Bash, `curl` and `jq` (an HTTP client and JSON response formatting).

The supplied `Containerfile` uses Python 3.12 and SQLite with FTS5. The project requires Python 3.11 or later.

### Optional requirements

| Component | Purpose |
| --- | --- |
| Apache Tika | Extraction of binary documents, such as PDF and Office files |
| OpenAI API-compatible embedding endpoint ₁ | Semantic search |
| Cohere API-compatible reranking endpoint ₂ | Reassessing result relevance |
| LiteLLM | Optional gateway to models and MCP integrations |
| ToolHive | Optional MCP server management and exposure |

₁ Embedding tests were performed using the `Qwen3-Embedding-0.6b` model (1024 dimensions), served through LiteLLM.

₂ Reranking tests were performed using the `Qwen3-Reranker-4b` model, served through LiteLLM.

These are the names of the models used during testing, not mandatory program requirements.

### Installation

The primary installation method is to build your own image from the supplied `Containerfile`. The build command and an example of running the image are provided in the Quick Start section. A diagnostic variant, `mdocs-tools` (container-tools), is also available with additional tools: `sqlite3`, `curl`, `jq` and `strace`. It retains the same `mdocs` entrypoint and is intended for troubleshooting without changing server functionality.

The project provides a `uv` configuration and the `uv.lock` dependency lockfile; run `uv sync` to set up a development environment, or build your own image for containerized use.

## Quick Start

```bash
# Terminal 1 — run the commands from the repository directory (rootless Podman on Linux).
# Use a new test directory; config init does not overwrite an existing file.

# Build the image.
podman build -f Containerfile -t localhost/mdocs:0.1.1 .

# Prepare a persistent data volume in your home directory (bind mount).
mkdir -p "$HOME/mdocs-demo/data" "$HOME/mdocs-demo/docs"
podman unshare chown 10001:10001 "$HOME/mdocs-demo/data"
chmod 755 "$HOME/mdocs-demo/docs"

# Initialize the configuration and SQLite database.
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  localhost/mdocs:0.1.1 config init
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  localhost/mdocs:0.1.1 db init

# Create an example document and index it in the demo namespace.
printf 'Demo API listens on port 8080.\n' > "$HOME/mdocs-demo/docs/service.txt"
chmod 644 "$HOME/mdocs-demo/docs/service.txt"
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  -v "$HOME/mdocs-demo/docs:/docs:ro,z" \
  localhost/mdocs:0.1.1 index /docs/service.txt --source demo --version stable

# Start the MCP server, exposing it only on a local host port.
# Leave the container running and open a second terminal.
podman run --rm --name mdocs-demo \
  -p 127.0.0.1:18087:8080 \
  -v "$HOME/mdocs-demo/data:/data:z" \
  localhost/mdocs:0.1.1 serve --transport streamable-http --host 0.0.0.0 --port 8080
```

```bash
# Terminal 2 — update the document without stopping the MCP server.
printf 'Demo API listens on port 8443.\n' > "$HOME/mdocs-demo/docs/service.txt"
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  -v "$HOME/mdocs-demo/docs:/docs:ro,z" \
  localhost/mdocs:0.1.1 index /docs/service.txt --source demo --version stable

# Search for the updated information through the running MCP endpoint.
# mdocs 0.1.1 uses stateless HTTP transport; the following request is
# a simple JSON-RPC tool test, not a fully featured MCP client.
curl -fsS -X POST http://127.0.0.1:18087/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_docs","arguments":{"query":"8443","source":"demo","version":"stable","mode":"keyword","limit":1}}}' \
  | jq '.result.structuredContent'
```

Example response for a new database (identifiers and scores depend on the contents of the database):

```json
{
  "results": [
    {
      "chunk_id": 2,
      "doc_id": 2,
      "ordinal": 0,
      "title": "service.txt",
      "heading": "",
      "source": "demo",
      "uri": "file:///docs/service.txt",
      "version": "stable",
      "revision": 2,
      "snippet": "Demo API listens on port [8443].",
      "score": 0.000001,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

## CLI interface

| Command | Purpose |
| --- | --- |
| `index` | Index, update and synchronize documentation |
| `search` | Search active document chunks |
| `get` | Read a particular document revision |
| `sources` | List active namespaces and their versions |
| `embed` | Backfill missing embeddings for active chunks |
| `serve` | Start the MCP server |
| `db` | Initialize the database, show statistics, create backups and rebuild FTS5 |
| `config` | Initialize and display the effective configuration |

For CLI queries, use the `--` separator and place the search phrase at the end, for example: `mdocs search --mode keyword -- "--prune --all"`. The separator prevents the beginning of the query from being interpreted as a CLI option; it does not enable literal search.

Full command reference: [CLI Reference](docs/CLI-REFERENCE.md).

## MCP interface

### Available tools

| Tool | Purpose |
| --- | --- |
| `search_docs` | Search documentation chunks with filters and ranking |
| `get_document` | Retrieve the contents of a selected revision with pagination |
| `list_sources` | List active namespaces and versions, including document counts |
| `document_history` | Retrieve document revision history within a given namespace and version |

A typical workflow involves finding a relevant chunk with `search_docs`, then retrieving the full content needed to answer the query with `get_document`. URIs, versions and identifiers allow the agent to refer to source material. For longer responses, the tools apply an output size limit and pagination; `max_output_tokens` is a conservative budget based on UTF-8 bytes, not an exact measurement using the model's tokenizer.

### Transports

| Transport | Purpose |
| --- | --- |
| STDIO | Direct process execution by an MCP client or intermediary, such as ToolHive |
| Streamable HTTP | Communication with the server through the `/mcp` endpoint |

Both transports have been verified locally using MCP Inspector. Integration through ToolHive, LiteLLM and AI clients such as Open WebUI and IDEs are intended deployment options; production testing remains to be completed.

See also: [MCP Reference](docs/MCP-REFERENCE.md), [Deployment](docs/DEPLOYMENT.md).

## Configuration

mdocs is configured through a TOML file, environment variables and optional CLI arguments. In the container image, the default configuration path is `/data/config.toml`, and the default database path is `/data/mdocs.sqlite3`.

Key environment variables:

| Variable | Value type | Purpose |
| --- | --- | --- |
| `MDOCS_CONFIG`, `MDOCS_DB_PATH` | `string` | Paths to the configuration and SQLite database |
| `MDOCS_TIKA_URL` | `string` | Document extraction endpoint |
| `MDOCS_EMBEDDING_URL`, `MDOCS_EMBEDDING_MODEL` | `string` | Embedding endpoint and model name |
| `MDOCS_RERANK_URL`, `MDOCS_RERANK_MODEL` | `string` | Reranking endpoint and model name |
| `MDOCS_SEMANTIC`, `MDOCS_RERANK` | `bool` | Default semantic search and optional reranking |
| `MDOCS_API_KEY`, `MDOCS_CA_BUNDLE` | `string` | API key for model services and path to a trusted CA bundle |
| `MDOCS_CHUNK_CHARS` | `int` | Maximum chunk size in characters |
| `MDOCS_CANDIDATE_K` | `int` | Configurable number of ranking candidates (before limiting result count) |
| `MDOCS_MAX_OUTPUT_TOKENS` | `int` | Estimated response size budget |
| `MDOCS_HTTP_PORT` | `int` | Listening port in Streamable HTTP mode |

### Configuration precedence

```mermaid
flowchart LR
    A["1. Invocation parameter<br/>(CLI / permitted MCP)"]
    B["2. Environment variable<br/>MDOCS_*"]
    C["3. TOML file<br/>config.toml"]
    D["4. Default value"]
    A -->|Unset| B
    B -->|Unset| C
    C -->|Unset| D
```

The first defined value takes precedence. MCP parameters that allow endpoint overrides require administrator approval; unapproved addresses are rejected.

The configuration can also define sources for repeated indexing and approved endpoints. Optional services require endpoint URLs and model names that match the actual environment. API keys should be supplied through a secure secrets mechanism or environment variable, rather than stored in the repository.

[Full configuration reference](docs/CONFIGURATION.md).

## Database administration

| Operation | Command | Purpose |
| --- | --- | --- |
| Statistics | `db stats` | Counts of active documents, revisions, chunks and embeddings |
| Backup | `db backup <destination>` | Native SQLite backup including committed WAL transactions |
| Rebuild FTS5 | `db rebuild` | Recreate the full-text index from the chunks table |
| Backfill embeddings | `embed` | Generate missing vectors for active chunks and the configured model |

The FTS5 index is automatically synchronized with the chunks table by SQLite triggers. `db rebuild` is not required after normal indexing, synchronization, documentation updates or embedding model changes. It is a recovery tool in the event of index inconsistency or a migration requiring the index to be recreated. It neither deletes revisions nor recomputes embeddings.

See also: [Database](docs/DATABASE.md) and [Troubleshooting](docs/TROUBLESHOOTING.md).

## Limitations in version 0.1.1

- Keyword mode tokenizes queries; there is no dedicated EXACT literal search that preserves syntax, such as special characters in CLI options.
- No per-namespace chunking policy or configuration of section depth, overlap or minimum chunk size.
- Extraction of tables, spreadsheets and presentations reduces their contents to text; it does not guarantee preservation of the complete structure, headers on every page or code formatting.
- Sphinx Inventory and the crawler require an appropriate documentation scope (e.g. `allowed-path`); automatic prefix discovery and suggestions are not available.
- Search does not perform dedicated deduplication of results relating to a page, module or anchored section, and does not apply a minimum relevance threshold.
- Inactive revision history remains in the database; dedicated commands for deleting namespaces and automatically pruning history are not available.
- Vector search uses batched linear scanning rather than a specialized ANN index.
- No built-in HTTP client authentication or namespace-level access control.
- The crawler does not automatically check `robots.txt`; the administrator should verify the conditions for accessing and downloading documentation. Nested archives are not automatically expanded.

Planned improvements: [Roadmap](docs/ROADMAP.md).

## Project status

**Current version: 0.1.1.**

Local tests using real documents and services have verified TXT/Markdown, web, Sphinx Inventory and ZIP/TAR.GZ indexing; PDF/DOCX/XLSX/PPTX extraction through Tika; revisions and synchronization; full-text and hybrid search; reranking and fallback; incremental embeddings; database backups and FTS5 rebuilding. All four MCP tools were tested over STDIO; direct Streamable HTTP transport was verified through initialization and keyword search.

Integration tests verified the server managed by ToolHive, calls to all four MCP tools through LiteLLM (including hybrid search with reranking), live documentation updates while the server was running, and direct Open WebUI integration over Streamable HTTP. The example Python client was also tested.

The automated test suite finished with `14 passed, 1 warning`, and `ruff` reported no errors. The scope of completed tests, their results and areas requiring further checks are described in [Validation](docs/VALIDATION.md). Deployment scenarios are described in [Deployment](docs/DEPLOYMENT.md).

## Documentation, development and license

| Document | Contents |
| --- | --- |
| [Tutorial](docs/TUTORIAL.md) | Practical examples, configuration and step-by-step tests |
| [CLI Reference](docs/CLI-REFERENCE.md) | Detailed command and option reference |
| [Configuration](docs/CONFIGURATION.md) | TOML parameters and environment variables |
| [Architecture](docs/ARCHITECTURE.md) | Data flow and module behavior |
| [Database](docs/DATABASE.md) | SQLite structure, revisions and administration |
| [MCP Reference](docs/MCP-REFERENCE.md) | Tools, parameters, transports and response formats |
| [Deployment](docs/DEPLOYMENT.md) | Running the server and integrating MCP clients |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Common problems and diagnostics |
| [Validation](docs/VALIDATION.md) | Scope and results of verification |
| [Roadmap](docs/ROADMAP.md) | Known limitations and planned extensions |

Suggestions, bug reports and change proposals can be submitted to the project repository. Do not include API keys or private documentation content in reports.

**License:** MIT — see [LICENSE](LICENSE).
