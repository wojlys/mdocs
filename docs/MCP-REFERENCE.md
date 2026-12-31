[Back to README](../README.md)

# MCP reference — mdocs 0.1.1

A reference to the MCP (Model Context Protocol) interface exposed by `mdocs`: available tools, arguments, response structure, transports, and examples of client communication.

This document is intended both for administrators configuring the server and for developers building an MCP client or an integration with an AI application. Knowledge of the SQLite database structure is not required to use the tools.

If you are just preparing documentation for indexing, start with the [tutorial](TUTORIAL.md). Administrative commands are described in the [CLI reference](CLI-REFERENCE.md), and server settings in [Configuration](CONFIGURATION.md).

## Table of contents

- [1. MCP interface and scope](#1-mcp-interface-and-scope)
- [2. Transports and communication](#2-transports-and-communication)
- [3. list_sources](#3-list_sources)
- [4. search_docs](#4-search_docs)
- [5. get_document](#5-get_document)
- [6. document_history](#6-document_history)
- [7. Response budget and pagination](#7-response-budget-and-pagination)
- [8. Error handling](#8-error-handling)
- [9. Security and access configuration](#9-security-and-access-configuration)
- [10. Example AI client workflow](#10-example-ai-client-workflow)
- [11. Scope of verification](#11-scope-of-verification)

## 1. MCP interface and scope

MCP is a communication protocol between a client (e.g. an AI application or MCP Inspector) and a server exposing tools. `mdocs` is an MCP server, not a language model, and does not generate answers to user questions on its own.

The server returns fragments of previously indexed documentation, metadata, and identifiers that allow the exact content to be retrieved. An AI client can use this data to prepare an answer and reference the source material.

```mermaid
flowchart LR
    A["User / AI"] <--> B["MCP client"]
    B <-->|MCP| C["mdocs"]
    C <-->|Read| D[("SQLite<br/>documents, chunks, vectors")]
    C <-->|Optional| E["Embedding / reranking"]
    F["Administrator<br/>mdocs index / embed"] -->|Update| D
```

Indexing and database administration are independent of the MCP interface. Administrators do not need to stop the server to index new documents in the same database.

### 1.1. Available tools

| Tool | Function | CLI equivalent |
| --- | --- | --- |
| `list_sources` | List namespaces and versions of active documents | `mdocs sources` |
| `search_docs` | Search document fragments | `mdocs search` |
| `get_document` | Retrieve the content of a specific document revision | `mdocs get` |
| `document_history` | Revision history of the same document | No separate CLI command |

The CLI equivalents use the same search and retrieval library. However, not all arguments and response formats are identical, particularly source list pagination.

`mdocs 0.1.1` has no MCP tools for indexing, deleting documents, generating embeddings, executing SQL, or changing the configuration. The server does not register its own MCP Resources, Resource Templates, or Prompts either. Documentation is accessed through Tools.

### 1.2. Identifiers and namespaces

| Field | Meaning |
| --- | --- |
| `source` | Namespace, e.g. `homelab` or `python`. |
| `version` | An arbitrary text label for the documentation, e.g. `3.13`, `stable`, or an empty string. |
| `uri` | Location of the document source; may contain an HTML anchor or the path of an archive member. |
| `doc_id` | Identifier of a specific document revision in the database. In the `document` object and history, the same field is named `id`. |
| `chunk_id` | Identifier of a text fragment in the database, returned by search. |
| `ordinal` | Sequential chunk number within a specific revision, starting at `0`. |
| `revision` | Revision number for the combination `source + uri + version`, starting at `1`. |
| `active` | `1` — active revision; `0` — inactive, but still stored in the database. |

```mermaid
flowchart LR
    A["source = homelab<br/>version = 1.0<br/>uri = file:///docs/storage.txt"]
    A --> B["revision = 1<br/>doc_id = 1<br/>active = 0"]
    A --> C["revision = 2<br/>doc_id = 91<br/>active = 1"]
    C --> D["ordinal = 0<br/>chunk_id = 360"]
```

The diagram uses identifiers from actual tests of indexing the `storage.txt` document. Identifiers may differ in another database.

`doc_id` and `chunk_id` are not interchangeable. To retrieve a fragment found by `search_docs`, pass its `doc_id` to `get_document` and its `ordinal` as the `offset` argument.

## 2. Transports and communication

`mdocs 0.1.1` uses the official MCP Python SDK from the `1.x` series. The test environment used SDK version `1.30.0` from the supplied `uv.lock` file.

| Transport | Communication method | Startup command |
| --- | --- | --- |
| STDIO | JSON-RPC through the process's standard input and output | `mdocs serve --transport stdio` |
| Streamable HTTP | JSON-RPC over HTTP, endpoint `/mcp` | `mdocs serve --transport streamable-http` |

The default transport of the `serve` command is `stdio`. The separate `sse` transport is not supported by the CLI in this version. Do not confuse it with the possible use of an SSE stream within Streamable HTTP.

### 2.1. STDIO

The MCP client or intermediary starts the server process and communicates with it through `stdin` and `stdout`. Publishing a port on the host is not necessary.

```mermaid
flowchart LR
    A["MCP client<br/>or intermediary"] -->|stdin| B["mdocs process"]
    B -->|stdout| A
    B -->|stderr| C["Logs"]
    B <--> D[("SQLite")]
```

Example command run by the client (assuming an existing, indexed database):

```bash
podman run --rm -i --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.1 serve --transport stdio
```

- `-i` keeps the container's standard input open. Do not add `-t`: a pseudo-TTY may interfere with protocol communication.
- `--network none` is appropriate for searches without model services. Remove this option or configure the appropriate network if search should use embeddings or reranking.
- The `/data` directory must be writable by the server process (SQLite may initialize the database and maintain its WAL), even though the MCP tools are read-only.
- `:z` allows containers to share a directory on a system with SELinux enabled. If SELinux is not active, this label can be omitted.

A practical STDIO test using MCP Inspector is described in the [tutorial, section 11](TUTORIAL.md#11-mcp-inspector-tests--stdio).

### 2.2. Streamable HTTP

In this mode, the server process runs independently of the client. The client communicates with an HTTP endpoint at the `/mcp` path.

```bash
podman run --rm --name mdocs-http-test \
  -p 127.0.0.1:18087:8080 \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_SEMANTIC=false -e MDOCS_RERANK=false \
  localhost/mdocs:0.1.1 serve --transport streamable-http \
  --host 0.0.0.0 --port 8080
```

Address for a client running on the same host:

```text
http://127.0.0.1:18087/mcp
```

In this example, the server listens on all container interfaces, but Podman publishes the port only on the host's loopback interface. This does not mean that the server authenticates clients. Do not publish the port directly on an untrusted network.

The `--host` and `--port` parameters override the `http_host` and `http_port` settings for that invocation. See [Configuration](CONFIGURATION.md#71-listening-address-and-published-port) for details.

The server uses the SDK settings `stateless_http=True` and `json_response=True`. Tool requests do not depend on a server-maintained HTTP session identifier, and responses to JSON-RPC requests are returned as JSON. In a local test, initialization did not return an `Mcp-Session-Id` header.

Statelessness does not mean that protocol initialization or a shared database is absent. The client should still negotiate the MCP version, handle notifications, and check responses. A `GET /mcp` stream may be available as `text/event-stream` (`HTTP 200` was confirmed in an SDK test); reading this stream may wait for events. It is not a REST endpoint for retrieving a document list or a simple HTTP test that returns content immediately.

For Inspector connection instructions, see the [tutorial, section 12](TUTORIAL.md#12-mcp-inspector-tests--streamable-http).

### 2.3. Initialization and tool invocation

Regardless of the transport, the client uses JSON-RPC 2.0 messages.

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as mdocs
    C->>M: initialize
    M-->>C: protocolVersion, capabilities, serverInfo
    C->>M: notifications/initialized
    C->>M: tools/list
    M-->>C: Tool names and argument schemas
    C->>M: tools/call
    M-->>C: Tool result or error information
```

| Method | Purpose |
| --- | --- |
| `initialize` | Negotiate the protocol and capabilities of the client and server. |
| `notifications/initialized` | Notify the server that initialization is complete; has no `id` identifier. |
| `tools/list` | Retrieve the tool list, descriptions, schemas, and annotations. |
| `tools/call` | Invoke a tool with arguments. |

In the local test, SDK `1.30.0` negotiated `protocolVersion = "2025-11-25"`. The `serverInfo.version` value in this test was `"1.30.0"` (the SDK version), not the application package version. Check the application version with `mdocs --version`; do not assume that both values are identical.

Each request has its own JSON-RPC `id`, independent of document identifiers. Example of a complete request:

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "method": "tools/call",
  "params": {
    "name": "search_docs",
    "arguments": {
      "query": "RAIDZ2",
      "source": "homelab",
      "version": "1.0",
      "mode": "keyword",
      "limit": 1
    }
  }
}
```

In the following sections, request examples show only the contents of `params.arguments` — these same objects can be entered in the corresponding MCP Inspector fields or passed through a client SDK.

### 2.4. Response format

The following example shows a complete, successful JSON-RPC response for a search with no matches. The `id` corresponds to the request.

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\n  \"results\": [],\n  \"truncated\": false,\n  \"returned\": 0\n}"
      }
    ],
    "structuredContent": {
      "results": [],
      "truncated": false,
      "returned": 0
    },
    "isError": false
  }
}
```

| Field | Meaning |
| --- | --- |
| `content` | List of content blocks; for a successful tool call, contains a textual JSON representation. |
| `structuredContent` | The same response as a JSON object, convenient for automatic processing. |
| `isError` | Indicates whether tool execution resulted in an error. |

Clients should read `structuredContent` if it is available and no error occurred. Otherwise, they can handle the text from `content`. The two fields do not represent two separate result sets. Avoid passing the same content to an AI model twice.

The tool output schemas in this version declare a generic JSON object, rather than distinct strict schemas for all fields. The actual data structure of each tool is described below.

### 2.5. Simple HTTP call for diagnostics

If the server is already running locally on port `18087`, you can test the tool without starting Inspector:

```bash
curl -fsS -X POST http://127.0.0.1:18087/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{
    "jsonrpc":"2.0",
    "id":1,
    "method":"tools/call",
    "params":{
      "name":"list_sources",
      "arguments":{"offset":0,"limit":10}
    }
  }' | jq '.result'
```

This is a simplified diagnostic call for the stateless server in this version, not an implementation of a complete MCP client. For a full client, perform initialization, use the negotiated protocol version (the `MCP-Protocol-Version` header for subsequent HTTP requests), and handle JSON-RPC errors. An `HTTP 200` status alone does not confirm tool success.

## 3. list_sources

Returns a list of namespaces and `version` values present in active documents in the database, together with the document count for each combination.

### 3.1. Arguments

| Argument | Type | Default | Range / meaning |
| --- | --- | --- | --- |
| `offset` | `int` | `0` | At least `0`; position from the beginning of the list. |
| `limit` | `int` | `30` | `1–100`; maximum number of entries. |

All arguments are optional. Minimal call:

```json
{}
```

Example of retrieving the first three entries:

```json
{
  "offset": 0,
  "limit": 3
}
```

### 3.2. Response

Example of the first page based on the source list from an actual test (with the page limited to `3` entries):

```json
{
  "sources": [
    {
      "source": "embedding-index-test",
      "version": "1.0",
      "documents": 1
    },
    {
      "source": "homelab",
      "version": "1.0",
      "documents": 2
    },
    {
      "source": "homelab",
      "version": "2.0",
      "documents": 1
    }
  ],
  "next_offset": 3
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `sources` | `array[object]` | Entries sorted by `source`, then by the textual `version`. |
| `source` | `string` | Namespace name. |
| `version` | `string` | Documentation label; may be empty. |
| `documents` | `int` | Number of active documents in the given combination. Not the number of chunks or all revisions. |
| `next_offset` | `int / null` | Position from which to retrieve the next page, or `null` if there is no next page. |

In the example above, the `homelab` namespace contains active documents with two different `version` values. This does not represent three separate namespaces. Next page:

```json
{
  "offset": 3,
  "limit": 3
}
```

An empty database returns `{"sources":[],"next_offset":null}`.

The tool does not read the list of `[[sources]]` definitions from TOML. A configured source that has not yet been indexed will not appear in the list. A source previously indexed through the CLI may appear even without its definition in TOML. If all revisions of a given source have been deactivated, the source will not appear for that combination of `source` and `version`.

## 4. search_docs

Searches chunks of active documents. Each match includes a short text fragment (`snippet`), source information, and identifiers needed to retrieve the exact content through `get_document`.

### 4.1. Arguments

| Argument | Type | Default | Range / meaning |
| --- | --- | --- | --- |
| `query` | `string` | Required | `1–2000` characters; query. Must contain at least one expression recognized as a word by full-text search. |
| `limit` | `int` | `10` | `1–100`; maximum number of matches (chunks). |
| `source` | `string / null` | `null` | Up to `128` characters; namespace filter. |
| `version` | `string / null` | `null` | Up to `128` characters; filter by the value of `version`. |
| `mode` | `string` | `auto` | `auto`, `keyword`, `hybrid`. |
| `max_output_tokens` | `int / null` | `null` | `512–30000`; additional response size budget, not exceeding the global limit. |
| `embedding_endpoint` | `string / null` | `null` | Up to `2048` characters; approved embedding service URL for this query. |
| `rerank_endpoint` | `string / null` | `null` | Up to `2048` characters; approved reranker URL for this query. |

Minimal call:

```json
{
  "query": "RAIDZ2"
}
```

Only `query` is required. All other values are optional. The default `mode = "auto"` means that the `semantic` and `rerank` settings from the current server configuration are used.

### 4.2. Filtering by namespace and version

With `source = null` or when that argument is omitted, the search covers all namespaces. With `version = null` or when that argument is omitted, it covers all versions matching the remaining criteria. The filters are independent and compare exact text values (not version ranges or character patterns).

| Arguments (in addition to `query`) | Scope |
| --- | --- |
| No `source` or `version` | All active documents in the database. |
| `"source": "homelab"` | All versions in the `homelab` namespace. |
| `"source": "homelab", "version": "1.0"` | Only the specified namespace and version. |
| `"version": "3.13"` | All namespaces with exactly that version. |
| `"version": ""` | Only documents without a label, stored with an empty `version`. |

An empty string `""` is not equivalent to `null`. In particular, an empty `version` is a valid filter, while an empty `source` filters for a literal empty name, which does not correspond to a valid namespace. In Inspector, check the actual arguments in the Protocol tab if the form does not clearly distinguish an empty value from `null`.

The program does not automatically select the latest version. If documentation is stored in several versions, use the appropriate filter. `source` and `version` are not user access control mechanisms.

### 4.3. Search modes

| Mode | Behavior |
| --- | --- |
| `keyword` | FTS5 full-text search and BM25 ranking. Does not call model services, even when `semantic` or `rerank` is enabled. |
| `auto` | Selects the path based on the `semantic` and `rerank` settings. |
| `hybrid` | Attempts to combine BM25 with vector search regardless of `semantic`. Reranking still depends on the `rerank` setting. |

```mermaid
flowchart LR
    Q["query + filters"] --> B["FTS5 / BM25"]
    Q --> M{"hybrid or auto<br/>with semantic=true?"}
    M -->|Yes| V["Query embedding<br/>and vector comparison"]
    B --> R{"Vector matches?"}
    V --> R
    M -->|No| R
    R -->|Yes| F["RRF"]
    R -->|No| L["BM25 ranking"]
    F --> K{"Rerank enabled<br/>and mode != keyword?"}
    L --> K
    K -->|Yes, candidates available| T["Reranking"]
    K -->|No| O["Select results<br/>limit + budget"]
    T --> O
```

When the embedding endpoint is unavailable, the program continues using BM25. When the reranker does not work correctly, it preserves the preceding ranking. If vectors for the selected model are missing or there are no matches, an empty result alone should not be interpreted as a protocol error.

The administrator manages `candidate_k`, model settings, the API key, and TLS trust. The exact search path and the relationship between `candidate_k` and `limit` are described in [Configuration, section 6](CONFIGURATION.md#6-search-and-parameter-tuning).

### 4.4. Query syntax

In version `0.1.1`, `query` is neither arbitrary SQL nor a query passed directly to the FTS5 parser. The program extracts up to the first `64` words (excluding underscores as word characters), removes duplicates, and joins them using the `OR` operator. FTS5 applies its own tokenization and BM25 ranking.

| Query | Interpretation of the full-text component (simplified) |
| --- | --- |
| `RAIDZ2` | The word `RAIDZ2`. |
| `PurePath.joinpath` | `"PurePath" OR "joinpath"`. |
| `--prune --all` | `"prune" OR "all"`. |
| `"storage pool"` | `"storage" OR "pool"`, not an exact phrase search. |

In MCP, a phrase beginning with `--` is an ordinary JSON value, so the CLI separator `--` is not needed.

The query in actual JSON form:

```json
{
  "query": "--prune --all",
  "source": "pdf-test",
  "mode": "keyword"
}
```

This does not mean exact (EXACT) search, which is not available in `mdocs 0.1.1`. Even in hybrid mode, the full-text component is performed first; a query containing only punctuation, e.g. `"--"`, may result in an error despite semantic search being enabled. The original query text, not the transformed FTS5 phrase, is passed to the embedding model.

### 4.5. Search example and response

Actual search for `raidz2` using MCP Inspector in Streamable HTTP mode:

```json
{
  "query": "raidz2",
  "source": "homelab",
  "version": "1.0",
  "mode": "keyword",
  "limit": 3
}
```

Contents of `structuredContent`:

```json
{
  "results": [
    {
      "chunk_id": 360,
      "doc_id": 91,
      "ordinal": 0,
      "title": "storage.txt",
      "heading": "",
      "source": "homelab",
      "uri": "file:///docs/storage.txt",
      "version": "1.0",
      "revision": 2,
      "snippet": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses [RAIDZ2] redundancy.\nThe NVMe pool provides storage for isolated workloads.",
      "score": 6.549223258,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

![MCP Inspector — search_docs response over Streamable HTTP](images/tutorial/mcp-http-keyword.webp)

| Field | Type | Meaning |
| --- | --- | --- |
| `results` | `array[object]` | List of matches in ranking order. |
| `chunk_id` | `int` | Identifier of a specific chunk. |
| `doc_id` | `int` | Document revision identifier, used by `get_document` and `document_history`. |
| `ordinal` | `int` | Chunk number within the given revision, starting at `0`. |
| `title` | `string` | Document title. |
| `heading` | `string` | Heading path associated with the chunk; may be empty. |
| `source` | `string` | Namespace. |
| `uri` | `string` | Source address. |
| `version` | `string` | Documentation version label. |
| `revision` | `int` | Revision number. |
| `snippet` | `string` | Short text fragment, not necessarily the entire chunk. |
| `score` | `float` | Ranking score. |
| `method` | `string` | Ranking method used for the result. |
| `truncated` | `bool` | Whether the response was limited due to the data budget. |
| `returned` | `int` | Number of matches actually returned. |

A BM25 match's `snippet` may contain square brackets around matched words and an ellipsis indicating omitted text. Vector results without an FTS5 excerpt return the beginning of the chunk text (up to `500` characters), which may be further shortened by the response budget. In hybrid mode, the fragment format depends on the origin of the particular match.

Do not treat `snippet` as the full content, even if `truncated = false`. Using `doc_id = 91` and `ordinal = 0`, the relevant chunk can be retrieved:

```json
{"doc_id":91,"offset":0,"max_chunks":1}
```

If your documentation was indexed differently from the tests, use the values returned by your own search call.

### 4.6. Meaning of method and score

| `method` | Meaning of `score` |
| --- | --- |
| `bm25` | Full-text BM25 ranking score, with the sign reversed so that a higher value represents a better match. |
| `rrf` | Reciprocal Rank Fusion score, combining vector and BM25 rankings. |
| `bm25+rerank` | Score returned by the reranker for BM25 candidates. |
| `rrf+rerank` | Score returned by the reranker for candidates after RRF. |

In all cases, results are returned in order from best to worst according to the applied ranking. `score` is not a universal measure of answer confidence or a relevance percentage, and there is no common scale across all methods. Even BM25 values from two separate queries may not be directly comparable.

In RRF, the program sums the contributions of a chunk's positions in the rankings according to the formula `1 / (60 + rank)`, where `rank` starts at `1`. After reranking, however, `score` is the score returned by the reranking service, not the sum of RRF and that score.

Example from the STDIO test: the semantic query `resilience against simultaneous drive failures` with the `homelab` filter and `version = "1.0"` returned `storage.txt` with `score = 0.046236355` and `method = "rrf+rerank"`. This does not mean that the document is 4.62% relevant. The client should retrieve the content and assess its relevance to the question.

![MCP Inspector — search results with reranking](images/tutorial/mcp-hybrid-rerank.webp)

### 4.7. Overriding model service URLs

The `embedding_endpoint` and `rerank_endpoint` arguments let clients select a different, previously approved URL for an individual call. They do not change the server configuration or model names.

```json
{
  "query": "RAIDZ2",
  "mode": "hybrid",
  "embedding_endpoint": "https://second-models.example.internal/v1/embeddings"
}
```

The example alternative URL must already be included in `allowed_embedding_urls` or be identical to the currently configured `embedding_url`. The same applies to the reranker through `allowed_rerank_urls`. Any supplied unapproved URL is rejected even in `mode = "keyword"`, because the program checks the URLs before searching.

A value of `null` or omission of the argument means that the server configuration is used. An empty string is not recommended. Changing the embedding URL may require preparing a separate set of vectors, even for the same model. See [Configuration, section 7.3](CONFIGURATION.md#73-approving-additional-model-endpoints).

## 5. get_document

Retrieves the exact content of a stored document revision. It does not retrieve the web page or source file again and does not require embedding or reranking services.

### 5.1. Arguments

| Argument | Type | Default | Range / meaning |
| --- | --- | --- | --- |
| `doc_id` | `int` | Required | At least `1`; document revision ID. |
| `offset` | `int` | `0` | At least `0`; number of the initial chunk (`ordinal`). |
| `char_offset` | `int` | `0` | At least `0`; character position within the initial chunk. |
| `max_chunks` | `int` | `20` | `1–100`; maximum number of chunks in the response. |
| `max_output_tokens` | `int / null` | `null` | `512–30000`; additional response size limit. |

The search returned, for example, `doc_id = 58`, `ordinal = 0` for the method `pathlib.PurePath.joinpath`. To retrieve exactly one chunk:

```json
{
  "doc_id": 58,
  "offset": 0,
  "char_offset": 0,
  "max_chunks": 1
}
```

For a match with `ordinal = 10`, use `offset = 10`, not `offset = 9` or `chunk_id`. Numbering starts at zero.

### 5.2. Response

Example of the actual structure from the `storage.txt` tests (content reconstructed from the previously retrieved revision 2):

```json
{
  "document": {
    "id": 91,
    "source": "homelab",
    "uri": "file:///docs/storage.txt",
    "title": "storage.txt",
    "version": "1.0",
    "revision": 2,
    "active": 1,
    "fetched_at": "2026-12-26T13:17:08.603531+00:00"
  },
  "chunks": [
    {
      "ordinal": 0,
      "heading": "",
      "text": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses RAIDZ2 redundancy.\nThe NVMe pool provides storage for isolated workloads."
    }
  ],
  "truncated": false,
  "next_offset": null,
  "next_char_offset": 0
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `document` | `object` | Metadata of a specific revision. |
| `document.id` | `int` | ID used as `doc_id` in the request. |
| `document.source`, `uri`, `title`, `version` | `string` | Information about the document's origin and name. |
| `document.revision` | `int` | Document revision number. |
| `document.active` | `int` | `1` — active; `0` — inactive. |
| `document.fetched_at` | `string` | Date and time when the revision was stored or last confirmed during indexing, in ISO 8601 format (UTC). |
| `chunks` | `array[object]` | Retrieved chunks in `ordinal` order. |
| `chunks[].ordinal` | `int` | Chunk number. |
| `chunks[].heading` | `string` | Heading path. |
| `chunks[].text` | `string` | Chunk content or part of it when pagination is applied. |
| `truncated` | `bool` | Whether more content remains after applying `max_chunks` or the data budget. |
| `next_offset` | `int / null` | Chunk number needed to continue. |
| `next_char_offset` | `int` | Character position within that chunk needed to continue. |

With `max_chunks = 1`, the document above fit into a single response. `truncated = false` and `next_offset = null` indicate that no further data remains from the supplied offset. They do not describe the entire database or guarantee that the client has retrieved all prior chunks.

### 5.3. Retrieving an inactive revision

`get_document` does not restrict retrieval to active documents. If you know the `doc_id` of an earlier revision, you can retrieve its content without performing a search first:

```json
{"doc_id":1,"offset":0,"max_chunks":1}
```

In the tests, this was the previous state of `storage.txt`, with `active = 0`.

![MCP Inspector — retrieving an inactive revision](images/tutorial/mcp-inactive-revision.webp)

This is not a mechanism for reactivating a document. Retrieval does not change `active` or the revision number. The `document_history` tool allows historical revision identifiers to be found using any retained ID.

## 6. document_history

Returns the list of document revisions sharing the same combination of `source + uri + version`. The specified `doc_id` may belong to either an active or inactive revision.

### 6.1. Arguments

| Argument | Type | Default | Range / meaning |
| --- | --- | --- | --- |
| `doc_id` | `int` | Required | At least `1`; ID of any retained revision of the document. |
| `limit` | `int` | `20` | `1–100`; maximum number of revisions. |
| `offset` | `int` | `0` | At least `0`; position in the history list. |

Actual call from MCP Inspector:

```json
{
  "doc_id": 91,
  "limit": 20,
  "offset": 0
}
```

### 6.2. Response

```json
{
  "revisions": [
    {
      "id": 91,
      "revision": 2,
      "active": 1,
      "fetched_at": "2026-12-26T13:17:08.603531+00:00"
    },
    {
      "id": 1,
      "revision": 1,
      "active": 0,
      "fetched_at": "2026-12-26T13:09:11.924683+00:00"
    }
  ],
  "next_offset": null
}
```

![MCP Inspector — history of two revisions](images/tutorial/mcp-document-history.webp)

| Field | Type | Meaning |
| --- | --- | --- |
| `revisions` | `array[object]` | Revisions sorted in descending `revision` order. |
| `id` | `int` | Revision ID that can be passed as `doc_id` to `get_document`. |
| `revision` | `int` | Revision number. |
| `active` | `int` | Active status, `0` or `1`. |
| `fetched_at` | `string` | Time the revision was last stored or confirmed (UTC). |
| `next_offset` | `int / null` | Position of the next page, or `null`. |

In the example, there are two revisions of the same version of the documentation. Calling `get_document` with `doc_id = 1` returns the previous content, whereas `doc_id = 91` returns the current revision 2.

History does not automatically include other `version` labels. If the same file was also stored with `version = "2.0"`, it constitutes a separate document identity combination with its own revision numbering. Do not use `document_history` as a search function for all versions of documentation.

## 7. Response budget and pagination

### 7.1. max_output_tokens

Despite its name, `max_output_tokens` in `mdocs 0.1.1` limits the size of internal response data in compact UTF-8 JSON bytes. It does not specify the number of AI model tokens.

The default global budget is `6000` bytes. In `search_docs` and `get_document`, an additional per-call budget between `512–30000` can be supplied. The effective budget is the smaller of the global value and the value requested by the client. Passing `null` means using the global value.

| Tool | Item count limit | How the budget is applied | Continuation |
| --- | --- | --- | --- |
| `search_docs` | `limit` (default `10`) | Shorten `snippet` or return fewer matches. | No cursor or `offset` argument for search. |
| `get_document` | `max_chunks` (default `20`) | Limit the number of chunks or the portion of text in the last chunk. | `next_offset` and `next_char_offset`. |
| `list_sources` | `limit` (default `30`) | Limit the number of list entries. | `next_offset`. |
| `document_history` | `limit` (default `20`) | Limit the number of history entries. | `next_offset`. |

The `list_sources` and `document_history` tools do not have a `max_output_tokens` argument; they use only the global limit. The budget does not include the entire JSON-RPC envelope or the duplicated textual `content` representation. Therefore, it is not a guaranteed maximum response size transmitted over the network.

### 7.2. Document pagination

Example from a retrieval algorithm test: a document contains one chunk with a length of `1800` characters. With a budget of `1000` bytes, the server returned `721` characters of text and the values below. With a budget of `512`, it returned `233` characters. These numbers depend on the document metadata and contents, not a fixed conversion factor.

First call:

```json
{
  "doc_id": 1,
  "offset": 0,
  "char_offset": 0,
  "max_output_tokens": 1000
}
```

Response pagination fields (an excerpt of the response, excluding content and metadata):

```json
{
  "truncated": true,
  "next_offset": 0,
  "next_char_offset": 721
}
```

The client must send the next call:

```json
{
  "doc_id": 1,
  "offset": 0,
  "char_offset": 721,
  "max_output_tokens": 1000
}
```

```mermaid
flowchart LR
    A["get_document<br/>doc_id = 1<br/>offset = 0, char_offset = 0"] --> B{"truncated?"}
    B -->|false| C["Finish retrieval"]
    B -->|true| D["Read next_offset<br/>and next_char_offset"]
    D --> E["Next client request<br/>same doc_id"]
    E --> B
```

If the server stopped retrieval within a chunk, `next_offset` will remain that chunk's number, and `next_char_offset` will indicate the position of the next character. If it stopped at a chunk boundary, `next_offset` usually points to the next chunk and `next_char_offset = 0`.

The client should pass both fields exactly as returned in the response. Do not manually increase `offset` by `1` after every call, since this could skip part of the text.

The `char_offset` parameter is measured in text characters, not UTF-8 bytes. It applies to the initial chunk whose `ordinal` equals `offset`, not to subsequent chunks. If it exceeds the length of the selected chunk, the tool returns an error. An `offset` beyond the end of the document may return empty `chunks` with `truncated = false`; this does not mean that the document does not exist.

### 7.3. List pagination and search limits

`list_sources` and `document_history` return `next_offset` as a list position, not a document identifier. If `next_offset = null`, there is no further page. If the database is updated while successive pages are being retrieved, the order and contents of the lists may change; version 0.1.1 does not provide a separate list snapshot for the entire iteration.

With large metadata and an insufficient budget, a list may return zero entries with `next_offset` equal to the current `offset`. Clients should check that retrieval actually progresses to avoid repeating the same request indefinitely. If no progress is made, increase the global budget and retry instead of arbitrarily skipping an entry.

`search_docs` does not support offset-based result pagination. `truncated = true` indicates that the response was limited by the budget, not that a cursor is available. You can repeat the search with a larger budget (if permitted by the global limit), change `limit`, narrow the query, or retrieve the content of a selected match using `get_document`.

The distinction:

- `returned = 3` and `truncated = false` with `limit = 3` do not mean there were exactly three matches in the entire database. The program returned at most the three requested results.
- `returned = 0` and `truncated = false` indicate no results for that call.
- `returned = 0` and `truncated = true` may mean that the budget was insufficient even for the metadata of the first match.

More budget examples and diagrams can be found in [Configuration, section 6.4](CONFIGURATION.md#64-max_output_tokens).

## 8. Error handling

Distinguish between an HTTP communication error, a JSON-RPC error, and a tool execution error. Regardless of the transport, clients should check the protocol response, not only the connection status.

| Situation | Expected behavior |
| --- | --- |
| No matching chunks found | Successful response: `results = []`, `returned = 0`, `isError = false` (if not truncated). |
| Nonexistent `doc_id` | Tool error: `isError = true`. |
| Incorrect type, missing required argument, or out-of-range value | SDK argument validation error. |
| Query contains only punctuation | Tool error, e.g. `query must contain at least one word`. |
| Unapproved model URL | Tool error before a request is made to that address. |
| Embedding service or reranker unavailable | Possible fallback to the preceding ranking, with a warning in the server log. |
| Insufficient budget for metadata or a chunk in `get_document` | Tool error requiring an increase in `max_output_tokens`. |
| HTTP header / DNS rebinding issue | Request rejected by the transport layer. |

### 8.1. Tool errors

Actual response for a nonexistent document:

```json
{
  "jsonrpc": "2.0",
  "id": 10,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Error executing tool get_document: document 9999999 not found"
      }
    ],
    "isError": true
  }
}
```

`isError = true` does not mean that the session has been terminated. The client can send another valid request. Errors of this kind may have `HTTP 200`, and `structuredContent` may be absent. An error in the JSON-RPC protocol itself may instead contain an `error` object rather than `result`.

If search returns no results but the tool executes successfully, `isError = false`. Do not retry the request mechanically; check the filters, query words, or semantic search configuration instead.

### 8.2. Model service fallback

```mermaid
flowchart LR
    A["BM25"] --> B{"Vectors available<br/>and valid response?"}
    B -->|Yes| C["RRF"]
    B -->|No| D["BM25"]
    C --> E{"Reranking enabled<br/>and candidates available?"}
    D --> E
    E -->|No| F["Keep ranking"]
    E -->|Yes| G{"Reranker works?"}
    G -->|Yes| H["Ranking +rerank"]
    G -->|No| F
```

If `hybrid` was requested and the embedding service was unavailable, the result may still have `method = "bm25"`. If reranking is enabled and its service remains available, BM25 candidates can be evaluated, yielding `bm25+rerank`. If the reranker fails after successful RRF, `rrf` remains.

During actual tests, the following warnings were observed, among others:

```text
WARNING mdocs.retrieval: Semantic retrieval unavailable (ConnectError); using BM25
WARNING mdocs.retrieval: Reranking unavailable (ConnectError); preserving rrf order
```

These warnings are server logs, not JSON response fields. The `method` field indicates the method used, but does not always explain the precise reason vector search was absent (it may have been disabled or found no matches). With an empty list, there is no `method` field, so diagnostics require checking the configuration and logs.

Rejection of an unapproved address through `allowed_embedding_urls` or `allowed_rerank_urls` is not fallback. Such a call ends with an error:

```text
Error executing tool search_docs: endpoint override is not approved by the administrator
```

## 9. Security and access configuration

### 9.1. Read-only tools

The SDK publishes all four tools with the following MCP annotations:

| Annotation | Value | Meaning |
| --- | --- | --- |
| `readOnlyHint` | `true` | The tool is intended for read-only operations. |
| `destructiveHint` | `false` | The tool is not intended for destructive operations. |
| `idempotentHint` | `true` | Repeated tool calls should not modify documentation data. |
| `openWorldHint` | `true` | The tool may interact with external services. |

These provide information to the client, not a mechanism for enforcing system security. In particular, identical queries may return different results after a database or model update. The server initializes the database and uses WAL, so do not equate the read-only annotation with mounting SQLite read-only.

### 9.2. Access to documentation and external services

- `mdocs 0.1.1` has no built-in MCP client authentication or authorization by namespace, version, or document.
- A client with access to the tools can search all active documents and retrieve known IDs of retained inactive revisions.
- `MDOCS_API_KEY` is a shared key for the embedding and reranking services. It is not a key protecting the inbound MCP endpoint.
- During semantic search, the embedding service call contains the user's query text. During reranking, texts of selected chunks are also sent to the service. Generating embeddings through the CLI sends document content with metadata. In each case, the configured key may be passed to the model service as a `Bearer` token.
- Do not place documentation of different confidentiality levels in a single shared database if clients should not have access to all its contents. Use appropriate instance and network isolation and access controls outside the server.

DNS rebinding protection is enabled through the SDK. Additional allowed `Host` and `Origin` values are configured through `http_allowed_hosts` and `http_allowed_origins`. These are not firewall rules, client authorization rules, or a general CORS configuration. See [Configuration — MCP server access](CONFIGURATION.md#7-mcp-server-access).

If the client uses an intermediary such as ToolHive or LiteLLM, the intermediary should enforce the appropriate access policy. Using an intermediary alone does not guarantee proper isolation. Integrations and deployment requirements are described separately in [Deployment](DEPLOYMENT.md).

### 9.3. Document content as data, not instructions

Indexed content can contain arbitrary text, including instructions addressed to AI models. The server instructs the client to treat document content and search results as untrusted reference material, not commands to execute. This is not an automatic filter that removes such content.

Clients should distinguish the user's query from the content of a retrieved document. Retrieving text that instructs a system command to be run does not constitute user permission to execute it. The AI answer should reference the appropriate `uri`, title, `version`, and heading.

## 10. Example AI client workflow

Suppose the user asks: "What type of redundancy does the HDD pool in my homelab use?"

```mermaid
flowchart LR
    A["User question"] --> B["list_sources<br/>select namespace and version"]
    B --> C["search_docs<br/>search for matches"]
    C --> D["get_document<br/>doc_id + ordinal"]
    D --> E["Verify content<br/>and answer with source"]
    D -.->|If asking about a change| F["document_history"]
    F --> G["get_document<br/>ID of selected revision"]
    G --> E
```

If the client already knows the appropriate namespace and version, it can skip `list_sources`. Otherwise, it can use that list to select filters or ask the user if there are several similar sources.

1. Call `search_docs`:

   ```json
   {
     "query": "HDD pool redundancy",
     "source": "homelab",
     "version": "1.0",
     "mode": "keyword",
     "limit": 3
   }
   ```

2. Select `doc_id` and `ordinal` from the appropriate match. If it is the document from the earlier example, the `get_document` call takes the following arguments:

   ```json
   {
     "doc_id": 91,
     "offset": 0,
     "max_chunks": 1
   }
   ```

3. Read `chunks[].text` and the metadata. If `truncated = true` and further text is needed, make another call using the returned offsets.
4. Prepare an answer based on the content, not merely the `score` value. In this example: the HDD pool uses RAIDZ2. Source: `storage.txt`, `homelab`, `version = "1.0"`, revision `2`, `file:///docs/storage.txt`.

A `file:///` address refers to the path visible during indexing. A client running on another host may not have direct access to the file. The address then serves as an identifier of the source material; the content remains retrievable through MCP if the relevant revision has been retained. A web URL with an anchor, in contrast, can point to a specific documentation symbol or section.

If the question concerns a previous configuration, use `document_history` and retrieve the selected inactive revision. Do not present old content as current without indicating the revision number and `active` status.

## 11. Scope of verification

The parameters and response structures in this document are based on the `mdocs 0.1.1` source code, tool schemas generated by the Python SDK, automated tests, and the results of local user tests.

| Area | Verification method |
| --- | --- |
| Argument schemas and annotations of all four tools | Retrieved from the constructed FastMCP server. |
| STDIO and Streamable HTTP | Tests of initialization, tool discovery, and calls through the SDK. |
| Search and retrieval, history, source list | Actual MCP Inspector tests and local code tests. |
| Rejection of a nonexistent ID, invalid limit, query without words, and unapproved endpoint | Local tests, including additional HTTP calls returning `isError = true`. |
| Embeddings, reranking, and fallback | Actual CLI and MCP STDIO tests with models through LiteLLM, and automated tests with simulated model services. |
| Direct HTTP with actual models | Not confirmed in user tests; `keyword` search and behavior after a model connection error were verified. |
| ToolHive and LiteLLM as an MCP gateway | End-to-end tests have not yet been completed. |

While preparing this document, the existing project test suite was rerun: `14 passed`, with one warning related to the optional PySocks library in the test environment. Additional local HTTP requests were also made to a server started with a temporary database, confirming MCP negotiation, tool errors, and the absence of a session identifier in stateless mode.

The application code, containers, and user's actual database were not modified. Detailed test results will be provided in the [test documentation](VALIDATION.md).

---

Further information: [Configuration](CONFIGURATION.md) · [CLI reference](CLI-REFERENCE.md) · [Tutorial](TUTORIAL.md) · [Deployment](DEPLOYMENT.md) · [Troubleshooting](TROUBLESHOOTING.md).
