[Back to README](../README.md)

# Application architecture — mdocs 0.1.1

This document describes how `mdocs` works internally: acquiring and processing documentation, splitting text into chunks, storing it in SQLite, performing keyword and semantic searches, and returning results to MCP clients.

The description covers the implementation of `mdocs 0.1.1`, not features planned for future releases.

## Table of contents

- [1. Logical architecture](#1-logical-architecture)
- [2. Document acquisition and processing](#2-document-acquisition-and-processing)
- [3. Chunking](#3-chunking)
- [4. Document identity and revisions](#4-document-identity-and-revisions)
- [5. Data storage and index updates](#5-data-storage-and-index-updates)
- [6. Keyword search](#6-keyword-search)
- [7. Semantic search](#7-semantic-search)
- [8. Result fusion and reranking](#8-result-fusion-and-reranking)
- [9. MCP interface and response budget](#9-mcp-interface-and-response-budget)
- [10. Concurrency and error handling](#10-concurrency-and-error-handling)
- [11. Responsibility boundaries and security](#11-responsibility-boundaries-and-security)
- [12. Application modules](#12-application-modules)

## 1. Logical architecture

`mdocs` is a documentation retrieval server, not a model that generates answers. Its purpose is to provide clients with relevant text passages alongside information about their origin.

The application separates two types of operations:

- **Indexing and administration** — acquiring documentation, extracting text, creating chunks, saving revisions, generating missing embeddings, and maintaining the database. Administrators perform these operations through the CLI.
- **Reading and searching** — accessing stored documentation through the CLI or MCP tools. Both interfaces use the same retrieval library.

```mermaid
flowchart LR
    A["Local files / HTTP(S)<br/>Sphinx / archives"] --> B["Acquisition<br/>and extraction"]
    T["Apache Tika<br/>(optional)"] <--> B
    B --> C["Chunking"]
    C --> D[("SQLite<br/>documents, chunks, FTS5, embeddings")]
    D <--> E["Search<br/>and retrieval"]
    E <--> F["CLI / MCP"]
    F <--> G["AI client"]
```

Apache Tika is required to extract binary documents, but not to search previously stored content. Embedding and reranking models are additional services used during retrieval, described later in this document.

A minimal deployment can operate offline, without Apache Tika or any AI model: local text documents and SQLite with FTS5 are sufficient.

### 1.1. Separation of processes and data

```mermaid
flowchart LR
    A["Administrator"] --> B["mdocs index / embed"]
    B --> D[("Shared data directory<br/>SQLite + WAL")]
    C["MCP client"] <--> E["mdocs serve"]
    D <--> E
    F["Administrator"] <--> G["mdocs search / get"]
    D <--> G
```

The indexer and MCP server may run in separate processes or containers. Sharing the index requires access to the same database file and SQLite auxiliary files in the same data directory.

The server does not keep the entire documentation collection permanently in memory. It reads data from SQLite when handling requests. Documents committed by a separate indexing process are therefore available to subsequent searches without restarting the server.

## 2. Document acquisition and processing

### 2.1. Source selection

The entry point is the `mdocs index` command. A source may be supplied directly through the CLI or defined in a `[[sources]]` table in the TOML configuration file.

The `kind` parameter determines how a document is accessed, not its format.

| `kind` value | Behavior |
| --- | --- |
| `auto` | Selects `web` for addresses beginning with `http://` or `https://`; otherwise selects `local`. |
| `local` | Reads a file or recursively scans a directory. |
| `web` | Fetches an HTTP(S) resource and may follow links found in HTML documents. |
| `sphinx` | Reads a Sphinx inventory and uses the documentation pages and objects referenced by it. |

There is no separate `kind = "binary"` or `kind = "https"`. A PDF file may be either a local document or a resource fetched over HTTP(S). The text extraction method is selected only after the data has been acquired.

When no location is specified, `mdocs index` processes the configured sources in sequence. The optional `--source` argument then restricts the selection to definitions with that name. When an explicit location is supplied, the argument assigns a namespace to the resource being indexed.

### 2.2. Text extraction

```mermaid
flowchart LR
    A["Input data"] --> B{"Archive?"}
    B -->|Yes| C["Read members<br/>without extracting to disk"]
    B -->|No| D{"Document format"}
    C --> D
    D -->|Text / Markdown| E["Decode text"]
    D -->|HTML| F["Extract HTML content"]
    D -->|Binary| G["HTTP PUT to Apache Tika"]
    E --> H["Document<br/>URI, title, text, Markdown flag"]
    F --> H
    G --> H
```

| Format | Processing | Result |
| --- | --- | --- |
| TXT, Markdown and other supported text files | Direct UTF-8 decoding (including BOM) or UTF-16 decoding with BOM | Document text; heading structure preserved for Markdown. |
| HTML | Trafilatura and lxml libraries | Extracted content, normally converted to Markdown. If Trafilatura produces no content, text from the HTML tree is used after removing selected navigation and technical elements. |
| PDF, DOCX, XLSX, PPTX and other supported binary formats | External Apache Tika server | Text returned by the service as `text/plain`. |
| ZIP and supported TAR archives | Read individual supported files and extract their content according to their formats | Separate documents with URIs containing archive member paths. |

The input file's structure is not always preserved. For example, Apache Tika may return rows with tab-separated columns for an XLSX file, but `mdocs` does not identify cells, table headers, or relationships between worksheets. It also does not guarantee preservation of PDF page boundaries or PPTX slide boundaries. OCR support, where available, depends on the external extractor's configuration.

### 2.3. HTTP(S) and Sphinx sources

In `web` mode, the application uses a URL queue and visits pages in breadth-first order (BFS). The `max_depth` limit specifies how deeply links may be followed, while `max_pages` limits the number of visited URLs. `allowed_paths` restricts permitted paths within the same scheme, host, and port. The same scope applies to redirects.

Sphinx provides an `objects.inv` file containing an inventory of documentation objects, such as modules, classes, functions, and methods, along with their references. It is not a copy of the complete documentation.

```mermaid
flowchart LR
    A["objects.inv<br/>object inventory"] --> B["Page URLs<br/>and HTML anchors"]
    B --> C["Fetch<br/>HTML pages"]
    C --> D["Full-page document"]
    B --> E["Match object<br/>to HTML anchor"]
    C --> E
    E --> F{"Content found?"}
    F -->|Yes| G["Object document<br/>with content"]
    F -->|No| H["Object document<br/>with inventory metadata"]
```

In `sphinx` mode, the application supports inventory version 2, decompresses its zlib-compressed content, and enqueues object URLs at depth `0`. Depending on the entry point, the regular starting page may also be in the queue. Scope and page count restrictions apply during acquisition.

After fetching HTML, the application attempts to find the element whose identifier matches the anchor, such as `#pathlib.PurePath.joinpath`. For a `dt` definition, it includes the content of the following `dd` element, if present. If the page was not fetched or the anchor could not be found, the object document may contain only inventory metadata and a reference.

As a result, a single HTML page may correspond to multiple documents in SQLite: the full page text and selected objects. These documents have different URIs. The `max_pages` limit applies to visited URLs, not to the number of created documents.

The Python `3.13` documentation test demonstrated the usefulness of this architecture: 77 documents were stored in the `python-sphinx-test` namespace, including a separate document for the `PurePath.joinpath` method and the full `pathlib.html` page.

### 2.4. Archives and limits

An archive is not extracted into the working directory. The application reads member contents directly from the archive and assigns them their own URIs, for example:

```text
file:///archives/homelab.zip!/storage.txt
file:///archives/homelab.tar.gz!/storage.txt
```

The application checks the number of members (`max_archive_members`), total declared uncompressed size (`max_archive_bytes`), and the size of the input and each individual member read (`max_download_bytes`). It rejects unsafe paths and symbolic links, among other cases, and skips nested archives.

These are not limits on total memory consumption. For details on configuration values and their scope, see [Configuration](CONFIGURATION.md).

## 3. Chunking

A chunk is a text fragment prepared during indexing, before any search query is submitted. It is the basic unit of keyword search, vector search, and reranking.

`mdocs 0.1.1` uses structural splitting for Markdown and text length-based splitting. It does not use an AI model to select split points.

### 3.1. Splitting Markdown

Example document:

```markdown
# Introduction

Documentation overview.

# Chapter 1

Chapter description.

## Section 1

Section description.

### Subsection 1

Details.

# Chapter 2

Description of the next chapter.
```

With the default `chunk_chars = 3600`, five chunks are created:

| `ordinal` | `heading` | Content (summary) |
| --- | --- | --- |
| `0` | Introduction | Heading and documentation overview |
| `1` | Chapter 1 | Heading and chapter description |
| `2` | Chapter 1 / Section 1 | Heading and section description |
| `3` | Chapter 1 / Section 1 / Subsection 1 | Heading and details |
| `4` | Chapter 2 | Heading and description of the next chapter |

`ordinal` is the sequential chunk number within a single document revision, starting at `0`. `heading` stores the heading hierarchy, and the corresponding Markdown heading line is also retained in the content.

ATX headings from `#` through `######` are recognized. Each recognized heading starts a new section regardless of its nesting level. Headings inside recognized fenced code blocks do not start a new section. This is not a complete Markdown parser.

### 3.2. Splitting a long section

```mermaid
flowchart LR
    A["Markdown section<br/>or document text"] --> B{"Text length<br/>≤ chunk_chars?"}
    B -->|Yes| C["Store remaining<br/>text as a chunk"]
    B -->|No| D["Find a line break<br/>within the limit"]
    D --> E{"Boundary in second<br/>half of the limit?"}
    E -->|Yes| F["Split text"]
    E -->|No| G["Find a space;<br/>otherwise split at the limit"]
    G --> F
    F --> H["Store chunk"]
    H -->|Remaining text| B
```

The default `chunk_chars` limit is `3600` characters, not tokens. A long section is split into successive fragments, preferably at a line break or a space. If no suitable boundary exists, the text is split at the limit. Leading and trailing whitespace is removed from the fragments.

Every fragment from the same section inherits its `heading`, but does not automatically receive a copy of the heading line in its `text` field. Chunks do not have configurable content overlap. Splitting does not guarantee that an entire code block, table row, or sentence stays within one fragment.

Changing `chunk_chars` does not modify existing records. Previously stored documents must be reindexed to apply the new limit. If the chunking result changes, a new revision is created.

## 4. Document identity and revisions

A logical document is identified by the combination of three fields:

- `source` — namespace;
- `uri` — location of the document or object;
- `version` — an arbitrary text label, allowing documentation releases or snapshots to be distinguished, for example.

Within that combination, `revision` identifies each successive stored revision. `doc_id` identifies a particular revision, not the entire document history.

```mermaid
flowchart LR
    A["homelab<br/>storage.txt"] --> B["version: 1.0"]
    A --> C["version: 2.0"]
    B --> D["revision: 1<br/>active: 0<br/>doc_id: 1"]
    B --> E["revision: 2<br/>active: 1<br/>doc_id: 91"]
    C --> F["revision: 1<br/>active: 1<br/>doc_id: 92"]
```

The diagram uses identifiers from the local test. Versions `1.0` and `2.0` are independent and both may contain active documents. A search without a `version` filter may return results from both versions. The application does not interpret labels as numbers or automatically select the latest release.

### 4.1. Reindexing

During indexing, a SHA-256 digest is calculated from the document title, extracted text, and chunking result. The application compares it with the latest revision having the same `source`, `uri`, and `version`.

```mermaid
flowchart LR
    A["Document after extraction<br/>and chunking"] --> B{"Revision<br/>exists?"}
    B -->|No| C["New document<br/>revision = 1"]
    B -->|Yes| D{"Identical<br/>digest?"}
    D -->|No| E["Deactivate previous revision<br/>and store new revision"]
    D -->|Yes| F{"active = 1?"}
    F -->|Yes| G["Refresh metadata<br/>unchanged"]
    F -->|No| H["Reactivate revision<br/>added"]
```

A change in a file's modification time alone does not create a new revision. The digest determines whether a revision is needed. The application does not search for identical content globally or across older revisions. Restoring content from several changes ago therefore creates another revision if the content differs from the latest one.

### 4.2. Source synchronization

The `--sync` option marks documents that were not found during a complete scan of a local source as inactive. It does not physically delete them from the database.

Synchronization covers the entire `source` and `version` combination. Running it on a single file instead of the entire previously indexed directory may therefore deactivate other documents in the same namespace and version.

Missing documents are not deactivated after incomplete local scans or when processing remote sources.

## 5. Data storage and index updates

SQLite stores all the components required for retrieval. Neither a separate vector database nor a standalone full-text search service is required.

```mermaid
erDiagram
    documents ||--o{ chunks : contains
    chunks ||--o{ embeddings : has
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
        int chunk_id PK, FK
        string model_key PK
        int dim
        blob vector
    }
```

The diagram shows the main relationships, not the complete column schema. The full-text index `chunks_fts`, its internal auxiliary tables, and `schema_version` also exist alongside these tables.

### 5.1. FTS5 index

FTS5 is SQLite's full-text search module. The `chunks_fts` virtual table uses `chunks` as its external content source. SQLite triggers automatically update the index when a chunk is inserted, modified, or physically deleted.

Changing `documents.active` does not remove text from FTS5. Search joins the `documents` table and restricts results to active revisions. Historical chunks remain in the index and may affect the word frequency statistics used by BM25.

### 5.2. Access to stored documents

Search operates only on active revisions (`active = 1`). Retrieval of a specific document by `doc_id` and revision history may also include inactive records.

SQLite stores text after extraction and chunking, not a complete copy of the original PDF, Office document, or HTML page. The database is not an archive from which the original document, including its formatting and images, can be reconstructed.

For the detailed schema, SQL examples, and administration, see [Database](DATABASE.md).

## 6. Keyword search

Keyword search uses SQLite FTS5 and the BM25 algorithm. It does not require a connection to an external service.

```mermaid
flowchart LR
    A["Query"] --> B["Split into words<br/>and join with OR"]
    B --> C["SQLite FTS5"]
    D["Filters: active,<br/>source, version"] --> C
    C --> E["BM25 ranking"]
    E --> F["Top k chunks"]
```

The query is split into sequences of Unicode alphanumeric characters. The application takes at most the first `64` word occurrences, removes duplicates, and builds an FTS5 query joining the words with the `OR` operator. Only chunks belonging to active documents within the requested scope are retrieved.

Example:

```text
Query: PurePath.joinpath
FTS5 query: "PurePath" OR "joinpath"
```

Similarly, the query `--prune --all` is analyzed as two words rather than a literal string. The safe CLI syntax for passing such a query is:

```bash
mdocs search --mode keyword -- "--prune --all"
```

The `--` separator ends CLI option parsing. It does not change FTS5 search behavior.

The index uses the `porter unicode61` tokenizer, which recognizes Unicode words and applies English stemming, among other features. It is not a specialist Polish-language analyzer.

### 6.1. BM25 scoring

BM25 evaluates relevance based on factors including the frequency of query words and the length of the fragment. In `mdocs 0.1.1`, index fields have different weights:

| Field | Weight |
| --- | --- |
| `title` | `3.0` |
| `heading` | `2.0` |
| `text` | `1.0` |

Consequently, a word occurrence in the title or heading carries more weight than an occurrence in the body text, all other relevant factors being comparable.

SQLite returns BM25 ranks with the opposite sign to the conventional interpretation of the algorithm. The application reverses that sign for the response so that a larger `score` corresponds to a better rank. This is not a probability or a percentage of relevance.

## 7. Semantic search

An embedding is a numerical vector representing text content in the space of a particular model. It allows passages with similar meaning to be found even if they do not contain the same words as the query.

### 7.1. Generating document embeddings

```mermaid
flowchart LR
    A[("SQLite<br/>active chunks")] --> B["Select missing vectors<br/>for model_key"]
    B --> C["title + heading + text<br/>embedding_batch batch"]
    C --> D["Embedding model"]
    D --> E["Check and normalize<br/>vectors"]
    E --> F[("SQLite<br/>embeddings")]
    F -.->|Next batch| B
```

The `mdocs embed` command or the `mdocs index --embed` option generates missing embeddings for all active chunks in the database, using the current endpoint and model. This operation is not restricted to the source currently being indexed.

The model receives the title, heading, and full text of each chunk combined. The default `embedding_batch` size is `16`. The application checks the number and indices of returned vectors, their dimensions, finite values, and nonzero norms, and then normalizes them.

In SQLite, each vector is stored as a `BLOB` containing little-endian `float32` values. At a dimension of `1024` (as with the tested `Qwen3-Embedding-0.6b` model), the vector alone occupies `4096` bytes, excluding table and index overhead.

Enabling `semantic = true` does not create embeddings by itself. A regular `mdocs index` invocation does not generate them automatically.

### 7.2. Model compatibility

A stored vector is associated with `chunk_id` and `model_key`. The key is a SHA-256 digest of the full `embedding_url` and `embedding_model` name, separated by a NUL character.

- Changing the endpoint URL or model name creates a different key. Missing embeddings must be generated for the new configuration.
- Vectors from the previous model remain stored in the database.
- Equal vector dimensions are not sufficient to guarantee semantic compatibility.
- Changing model weights under the same name and URL does not change the key. The application does not automatically detect such a replacement. Running `mdocs embed` again will not replace existing vectors associated with the same key. A safe approach is to use a distinct model name or rebuild the embedding index in a controlled scope.

### 7.3. Comparing queries with stored vectors

```mermaid
flowchart LR
    A["Query"] --> B["Embedding model"]
    B --> C["Query vector"]
    D[("SQLite<br/>active embeddings")] --> E["Filter model_key,<br/>dimension, source and version"]
    E --> F["Cosine similarity<br/>dot product"]
    C --> F
    F --> G["Top k chunks"]
```

Every semantic search requires a query vector to be obtained. Even when all document embeddings are already stored in the database, this operation cannot be performed without a working embedding endpoint.

The application retrieves matching vectors in batches of `256` records and compares them using NumPy. Since the vectors are normalized, their dot product corresponds to cosine similarity within floating-point precision.

No ANN (Approximate Nearest Neighbor) index is used. The application scans all vectors within the selected scope and retains, among other data, the current batch and a heap of the highest-ranked candidates in memory. Computational cost grows with the number of eligible embeddings and their dimensions. Restricting search using `source` and `version` may reduce that cost.

## 8. Result fusion and reranking

### 8.1. Retrieval flow

```mermaid
flowchart LR
    A["Query"] --> B["BM25<br/>up to k candidates"]
    A --> C{"Hybrid mode?"}
    C -->|Yes| D["Vector search<br/>up to k candidates"]
    B --> E["RRF<br/>if vector results exist"]
    D --> E
    B -->|No vector results| F["BM25 list"]
    E --> G["List of up to k candidates"]
    F --> G
    G --> H{"Reranking enabled<br/>and mode ≠ keyword?"}
    H -->|Yes| I["Reranking model"]
    H -->|No| J["Select up to limit results"]
    I --> J
    J --> K["Response budget"]
```

Keyword search is always performed. Vector search is also performed for `mode = "hybrid"`, or for `mode = "auto"` when `semantic = true`. In `keyword` mode, no model service calls are made.

### 8.2. RRF — Reciprocal Rank Fusion

BM25 and vector similarity use different scales. Instead of adding their scores directly, the application combines their ranking positions using RRF:

```text
RRF = sum of 1 / (60 + ranking position)
```

Positions start at `1` in each list, and the constant `60` is hardcoded in the implementation. If the same chunk appears in both lists, its two contributions are added together. Common chunks are identified by `chunk_id`, not by similarity of content.

After combining the lists, the application retains at most `k` candidates. Two different chunks containing the same text may remain in the results (for example, when the same documentation has been indexed in different namespaces).

### 8.3. Reranking

An embedding model creates text representations for comparison, whereas a reranker receives the query and the text of selected chunks directly. It evaluates their relevance to the query.

The reranker does not modify stored embeddings, and changing the reranking model does not require them to be recalculated.

The application sends the query, full content of the selected chunks (the `text` field), model name, and a `top_n` value equal to the number of submitted candidates to the reranking service. Results are ordered by the returned `relevance_score`. The service may return fewer entries than it received.

The number of candidates for each search method is calculated as:

```text
k = max(candidate_k, limit)
```

For example, with `candidate_k = 25` and `limit = 3`, each search method may return up to 25 chunks. RRF may combine up to 50 distinct chunks, but at most 25 of them are sent to the reranker. The client receives at most 3 results. If the configured `limit` is greater than `candidate_k`, the application uses the larger value as `k`.

The number of candidates is not automatically adjusted to the token limits of a particular reranking model. Parameter selection is described in [Configuration — candidate_k and result limit](CONFIGURATION.md#63-candidate_k-and-result-limit).

### 8.4. Meaning of method and score

| `method` | Source of ranking order and `score` |
| --- | --- |
| `bm25` | BM25 keyword ranking |
| `rrf` | RRF, when vector search returns candidates |
| `bm25+rerank` | Reranker assessment of BM25 candidates |
| `rrf+rerank` | Reranker assessment of RRF candidates |

For methods ending in `+rerank`, the `score` value comes from the reranker rather than a sum of the reranker and RRF scores. Numeric scores returned by different methods should not be directly compared or interpreted as probabilities.

## 9. MCP interface and response budget

The server uses the official MCP Python SDK and the FastMCP class. It exposes four tools: `list_sources`, `search_docs`, `get_document`, and `document_history`. The CLI uses the same retrieval and reading library.

```mermaid
sequenceDiagram
    participant K as AI / MCP client
    participant M as mdocs
    participant D as SQLite
    K->>M: search_docs(query, source, version)
    M->>D: Search active chunks
    D-->>M: Candidates
    M-->>K: Metadata, snippet, doc_id, ordinal
    K->>M: get_document(doc_id, offset)
    M->>D: Read stored revision
    D-->>M: Chunk text
    M-->>K: Content and pagination information
```

The diagram shows the minimum path for locating and reading a fragment. Hybrid mode adds calls to the relevant model services before search results are returned.

A `snippet` is an excerpt of the content prepared for the search response. For FTS5 results it usually contains matching words highlighted in square brackets. For vector results without a corresponding FTS5 match, it is the beginning of the chunk text. The full text can be retrieved through `get_document`.

The `max_output_tokens` parameter limits the size of response data, but its name is conventional: in the implementation of `mdocs 0.1.1`, size is measured in bytes of compact JSON encoded in UTF-8. It is not a model-specific token count or a limit on the complete MCP message including the protocol envelope.

If the budget is exceeded, the application may shorten a `snippet` or return fewer results. Document retrieval supports pagination at the chunk level and at the character level within a chunk, allowing the client to obtain the next portion of text in a subsequent call.

For detailed arguments, response structures, and transports, see [MCP reference](MCP-REFERENCE.md).

## 10. Concurrency and error handling

### 10.1. Updates while the server is running

SQLite is initialized in WAL (Write-Ahead Logging) mode. Each saved document revision and its chunks are stored in a single transaction. FTS5 triggers update the index as part of the same transaction.

```mermaid
sequenceDiagram
    participant I as Indexer
    participant D as SQLite (WAL)
    participant S as MCP server
    I->>D: BEGIN IMMEDIATE
    I->>D: Deactivate old revision
    I->>D: Insert new revision and chunks
    S->>D: Search before COMMIT
    D-->>S: Last committed state
    I->>D: COMMIT
    S->>D: New search
    D-->>S: New active revision
```

WAL allows concurrent reading and writing, but SQLite still permits only one active writer at a time. `mdocs` sets the lock wait timeout to `30000` ms.

A transaction covers one document, not the entire scan of all sources. During indexing, a client may see some documents already updated and others not yet processed. Keyword search, vector search, and subsequent pages of retrieval also do not share one transaction spanning all client requests.

Running one administrative indexing task within a given scope at a time is recommended. Concurrent scans using `--sync` may have different lists of discovered files.

### 10.2. External service failures

```mermaid
flowchart LR
    A["Search"] --> B["BM25"]
    B --> C{"Semantic search<br/>returns candidates?"}
    C -->|Yes| D["RRF"]
    C -->|No / error / disabled| E["BM25"]
    D --> F{"Reranking enabled<br/>and results available?"}
    E --> F
    F -->|No| G["Keep current list"]
    F -->|Yes| H{"Reranking<br/>successful?"}
    H -->|Yes| I["Return bm25+rerank<br/>or rrf+rerank"]
    H -->|No| G
```

| Failure | Application behavior |
| --- | --- |
| Documentation server unavailable | Acquisition fails and the indexing report is incomplete. Previously stored documents remain in the database. |
| Apache Tika unavailable | Extraction fails for documents that require this service. Other documents may still be processed. |
| Embedding endpoint unavailable during `mdocs embed` | Generating missing embeddings ends with an error; previously committed vector batches remain in the database. |
| Embedding endpoint unavailable during search | The BM25 list is retained. If reranking is enabled and available, it can still evaluate BM25 candidates. |
| Reranking endpoint unavailable | BM25 or RRF ranking order is retained. |

Search may successfully return an empty list if no matches are found. When semantic search is unavailable and none of the query words match in FTS5, the BM25 fallback may also produce an empty result.

Not every error is handled by falling back to an alternative method. For example, an invalid query, database error, or incompatible schema version may cause the entire call to fail.

## 11. Responsibility boundaries and security

```mermaid
flowchart LR
    A["Administrator<br/>CLI and configuration"] --> B["Trusted mdocs process"]
    C["MCP client"] -->|Read-only tools| B
    B <--> D[("SQLite")]
    B -->|Indexing| E["Documentation sources<br/>and Apache Tika"]
    B -->|Text / query| F["Embedding and<br/>reranking services"]
```

- The MCP client has no tools for indexing, changing configuration, or executing arbitrary SQL statements. However, it may retrieve inactive revisions by identifier.
- `source` and `version` are search filters, not authorization or data isolation mechanisms between users.
- An MCP client may override a model service URL only if it matches the configured endpoint or is present in the corresponding `allowed_embedding_urls` / `allowed_rerank_urls` list. This mechanism does not check whether the actual model is compatible with stored vectors.
- During embedding generation, chunk content is sent to the embedding endpoint. During search, the query is sent to that endpoint, and candidate texts are also sent to the reranker. A binary document is sent to Apache Tika as input data. Trusted services should be used.
- `api_key` configures the shared key for outgoing requests to embedding and reranking services. It is not a key protecting MCP access and is not used for authentication with Apache Tika.
- HTTP transport host and origin restrictions help protect against DNS rebinding, among other purposes. They do not replace authentication, authorization, or network security controls.
- Document content is untrusted reference material. The server informs MCP clients of this in its instructions, but cannot independently guarantee that an AI client will resist instructions embedded in documentation (prompt injection).

`mdocs` can communicate directly with model services that implement the required API formats. LiteLLM as an AI gateway is optional; ToolHive is not required for local operation either.

For more information, see [Configuration](CONFIGURATION.md) and [Deployment](DEPLOYMENT.md).

## 12. Application modules

The application source code is located in `src/mdocs/`.

| Module | Responsibility |
| --- | --- |
| `cli.py` | Administrative commands, CLI arguments, server startup, and result output. |
| `config.py` | Configuration model, reading TOML and environment variables, and parameter validation. |
| `ingest.py` | File acquisition, HTTP(S), Sphinx, archive handling, and text extraction through Tika. |
| `chunking.py` | Splitting document content into fragments while accounting for Markdown headings. |
| `db.py` | SQLite initialization, schema, document and revision storage, FTS5 triggers, statistics, backup, and FTS5 rebuilding. |
| `retrieval.py` | BM25, embeddings, vector similarity, RRF, reranking, response budget, and chunk retrieval. |
| `server.py` | MCP tool definitions, their arguments and restrictions, and FastMCP configuration. |

```mermaid
flowchart LR
    A["cli.py"] --> B["ingest.py"]
    A --> C["retrieval.py"]
    A --> D["server.py"]
    B --> E["chunking.py"]
    B --> F["db.py"]
    D --> C
    D --> F
    C --> F
    G["config.py"] -.-> A
    G -.-> B
    G -.-> C
    G -.-> D
```

The diagram shows the main logical dependencies, not all Python imports.

For commands, see [CLI reference](CLI-REFERENCE.md). For the scope of completed tests, see [Validation](VALIDATION.md). For limitations and planned extensions, see [Roadmap](ROADMAP.md).

---

[Back to README](../README.md)
