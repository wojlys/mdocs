[Back to README](../README.md)

# CLI reference — mdocs 0.1.1

A complete reference for the mdocs command-line interface: syntax, argument types, default values, ranges, response formats, and exit codes. This document covers version 0.1.1.

If you are using mdocs for the first time, start with the [tutorial](TUTORIAL.md). For configuration details, see [Configuration](CONFIGURATION.md), and for equivalent operations available through MCP, see the [MCP reference](MCP-REFERENCE.md).

## Table of contents

- [1. Syntax and global options](#1-syntax-and-global-options)
- [2. index — indexing documentation](#2-index--indexing-documentation)
- [3. search — searching](#3-search--searching)
- [4. get — retrieving a document revision](#4-get--retrieving-a-document-revision)
- [5. sources — listing namespaces](#5-sources--listing-namespaces)
- [6. embed — backfilling embeddings](#6-embed--backfilling-embeddings)
- [7. serve — running the MCP server](#7-serve--running-the-mcp-server)
- [8. db — database administration](#8-db--database-administration)
- [9. config — configuration](#9-config--configuration)
- [10. Exit codes and automation](#10-exit-codes-and-automation)
- [11. CLI capabilities in version 0.1.1](#11-cli-capabilities-in-version-010)

## 1. Syntax and global options

### 1.1. Conventions

```text
mdocs [OPTIONS] COMMAND [ARGS]...
```

- Items in square brackets are optional.
- A positional argument, such as `location`, is supplied without an option name.
- An option that takes a value, such as `--source NAME`, requires both the option name and its value.
- A `bool` flag, such as `--sync`, enables a feature by its presence. Where a `--no-...` form is available, the feature can also be explicitly disabled.

Throughout this reference, commands are written as `mdocs ...` to distinguish the program's syntax from Podman options. The supplied container image uses `mdocs` as its entrypoint, so the program arguments are placed **immediately after the image name**. For example, assuming a data directory prepared as described in the [tutorial](TUTORIAL.md#13-test-directories):

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.1 \
  search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"
```

Do not repeat the word `mdocs` after the image name. If the source is a local file, directory, or archive, also mount the directory containing the documents, preferably read-only. Specify the path visible **inside the container**, such as `/docs/storage.txt`. For offline operation, `--network none` is a Podman option, not an mdocs option. Omit it for operations requiring web access, Tika, or model services. If SELinux is not enabled on the host, you may omit `:z`, retaining `:ro` for read-only mounts.

### 1.2. Global options

Global options are placed before the command name.

| Option | Type | Default | Meaning |
| --- | --- | --- | --- |
| `--config PATH` | string (path) | `MDOCS_CONFIG` or XDG path | Selects the TOML configuration file. |
| `--verbose`, `-v` | bool | false | Enables DEBUG-level logging. |
| `--version` | bool | false | Displays the program version and exits. |
| `--install-completion` | bool | false | Installs command completion for the current shell using Typer. |
| `--show-completion` | bool | false | Displays the completion script for the current shell. |
| `--help` | bool | false | Displays help and exits. Also available for every subcommand. |

```bash
mdocs --version
mdocs --help
mdocs index --help
mdocs db backup --help
mdocs --config /data/alternative.toml config show
mdocs -v search --mode keyword -- "RAIDZ2"
```

In the project image, the default values of `MDOCS_CONFIG` and `MDOCS_DB_PATH` are `/data/config.toml` and `/data/mdocs.sqlite3`, respectively. Outside the image, the default paths are derived from `XDG_CONFIG_HOME` and `XDG_DATA_HOME`, with fallback paths in the home directory.

The `--config` option selects the TOML file but does not change configuration precedence. In particular, an explicitly set `MDOCS_DB_PATH` environment variable still takes precedence over `db_path` in the selected file. See [Configuration](CONFIGURATION.md).

**Distinguishing the uses of `--version`:**

| Syntax | Meaning |
| --- | --- |
| `mdocs --version` | Program version, e.g. 0.1.1. |
| `mdocs index /docs --version stable` | Documentation label assigned when indexing an explicit location. |
| `mdocs search --version stable -- "RAIDZ2"` | Filters documents whose label is exactly equal to stable. |

> Command completion applies to the shell in which the program runs. Installing completion in a disposable container does not automatically configure the host shell. DEBUG logs may contain details of infrastructure and HTTP operations; review their contents before sharing them.

### 1.3. Command list

| Command | Function | Output on stdout |
| --- | --- | --- |
| [`index`](#2-index--indexing-documentation) | Adding, updating, and synchronizing documentation | JSON, one object per source |
| [`search`](#3-search--searching) | Searching active chunks | JSON object |
| [`get`](#4-get--retrieving-a-document-revision) | Retrieving a specific document revision | JSON object |
| [`sources`](#5-sources--listing-namespaces) | Listing active namespaces and their versions | JSON array |
| [`embed`](#6-embed--backfilling-embeddings) | Backfilling missing vectors | JSON object |
| [`serve`](#7-serve--running-the-mcp-server) | Starting the MCP server | MCP protocol over STDIO; in HTTP mode, responses via the endpoint |
| [`db`](#8-db--database-administration) | SQLite database operations | Depends on the subcommand |
| [`config`](#9-config--configuration) | Configuration operations | Depends on the subcommand |

## 2. index — indexing documentation

### 2.1. Syntax

```text
mdocs index [OPTIONS] [location]
```

`location` (string, optional) — a file or directory path, or an HTTP(S) URL. If no location is supplied, the command selects sources defined in the configuration.

| Option | Type | Default | Meaning |
| --- | --- | --- | --- |
| `--source NAME`, `-s NAME` | string | Depends on mode | Namespace for an explicit location, or the name of a source defined in TOML. |
| `--kind KIND` | string | `auto` | Source type: auto, local, web, or sphinx. |
| `--version LABEL` | string | `""` | Arbitrary documentation text label, up to 128 characters. |
| `--sync` / `--no-sync` | bool | false | Enables / disables deactivation of missing documents after a complete local scan. |
| `--extract-endpoint URL` | string | `tika_url` from configuration | Overrides the Tika HTTP PUT-compatible extraction service URL for this invocation. |
| `--max-pages N` | int | 100 | Limit on page URLs visited, from 1 to 10000. |
| `--max-depth N` | int | 2 | Maximum depth for following HTML links, from 0 to 20. |
| `--allowed-path PATH` | string (list, repeatable option) | No explicit list | Restricts the scope of URL paths in web and sphinx modes. |
| `--embed` / `--no-embed` | bool | false | Enables / disables embedding backfill after indexing. |
| `--embedding-endpoint URL` | string | `embedding_url` from configuration | Overrides the embedding endpoint URL for this invocation. |

The table values for `kind`, `version`, `max_pages`, `max_depth`, and `allowed_paths` apply to an explicitly specified location. Indexing sources defined in TOML has different semantics, as described below.

### 2.2. Selecting a source

```mermaid
flowchart LR
    A["mdocs index"] --> B{"Location supplied?"}
    B -->|Yes| C["Explicit location<br/>CLI settings"]
    B -->|No| D{"--source supplied?"}
    D -->|Yes| E["Named source<br/>from configuration"]
    D -->|No| F["All sources<br/>from configuration"]
```

| Invocation | Interpretation |
| --- | --- |
| `mdocs index /docs --source homelab` | Indexes the /docs directory in the homelab namespace. |
| `mdocs index /docs` | Indexes the /docs directory; the namespace name is the text provided as location, namely /docs. |
| `mdocs index --source homelab` | Indexes the source or sources named homelab in the configuration. |
| `mdocs index` | Indexes all sources in the configuration. |

For an explicit location, the `source` namespace name must contain between 1 and 128 characters. If no name is supplied (or it is empty), the value of `location` itself is used, not the filename. It is best to assign short, unambiguous names yourself.

If no `location` is supplied, the program uses the `[[sources]]` objects saved in the configuration, for example:

```toml
[[sources]]
name = "homelab"
location = "/docs"
kind = "local"
version = "1.0"

[[sources]]
name = "python-pathlib"
location = "https://docs.python.org/3.13/library/pathlib.html"
kind = "web"
version = "3.13"
max_depth = 0
max_pages = 1
allowed_paths = ["/3.13/library/pathlib.html"]
```

```bash
mdocs index --source homelab
mdocs index
```

In this mode, the `--kind`, `--version`, `--allowed-path`, `--max-pages`, and `--max-depth` options **do not override individual source settings from TOML** in version 0.1.1. To change these settings, edit the configuration or provide an explicit location with the appropriate options. The `--sync`, `--embed`, `--extract-endpoint`, and `--embedding-endpoint` options still apply to the entire invocation.

If none of the configured sources match, the command exits with the error `no matching configured source; provide a location or edit config`.

### 2.3. Source type

| `--kind` | Behavior |
| --- | --- |
| `auto` | Defaults to web for locations starting with http:// or https://, and local otherwise. Does not automatically detect Sphinx Inventory. |
| `local` | Reads a file or recursively scans a directory. |
| `web` | Retrieves a web page or HTTP(S) file; may follow HTML links within the allowed scope. |
| `sphinx` | Retrieves Sphinx Inventory v2 (objects.inv) and indexes documentation pages and objects. |

The source type determines how the data is acquired, not the document format. For example, `--kind local` with a PDF file still requires the Tika service. The format is recognized based on the file extension and, for HTTP, the content type.

Markdown files — `.md`, `.markdown`, and `.mdx` (including React MDX) — are treated as Markdown: the first level-1 heading is used as the document title and the body is stored as Markdown.

```bash
mdocs index /docs/storage.txt --source homelab --version 1.0
mdocs index /docs --source homelab --version 1.0 --kind local
mdocs index /archives/homelab.zip --source homelab-archive --version 1.0
mdocs index /binary/sample.pdf --source pdf-test \
  --extract-endpoint http://tika.example.internal:9998/tika
```

Directory scans skip hidden files, hidden subdirectories, symbolic links encountered during scanning, and files with unsupported extensions. An explicitly specified file is read without applying the directory scan's extension filter; for an unrecognized format, the program may invoke Tika. Archives are not extracted to disk; nested archive entries are not recursively indexed.

### 2.4. Restricting web and Sphinx indexing

Single page:

```bash
mdocs index https://docs.python.org/3.13/library/pathlib.html \
  --source python --version 3.13 --kind web \
  --max-depth 0 --max-pages 1 \
  --allowed-path /3.13/library/pathlib.html
```

Sphinx documentation:

```bash
mdocs index https://docs.python.org/3.13/objects.inv \
  --source python-sphinx-test --version 3.13 --kind sphinx \
  --max-depth 0 --max-pages 1 \
  --allowed-path /3.13/objects.inv \
  --allowed-path /3.13/library/pathlib.html
```

- `--max-depth 0` prevents following links found on HTML pages. In Sphinx mode, the program still selects object URLs directly from the inventory.
- `--max-pages` limits the number of page URLs visited, not the number of saved documents, Sphinx symbols, archive files, or chunks. It does not include the separate inventory download.
- `--allowed-path` can be specified multiple times. Each value specifies an exact URL path or a prefix ending at a path segment boundary. Matching is restricted to the same scheme, host, and port; redirects are also checked. These are not regular expressions.
- The default scope is the directory derived from the initial URL. For a URL ending in a slash, this is the path itself. For a file URL, it is the parent directory.
- In Sphinx mode, an explicit allowlist must also include the path of the inventory being retrieved. The paths are not appended to the URL following `index`.
- The delay between successive downloads (`crawl_delay`, 0.1 seconds by default) is set in the source configuration, not through a separate CLI option.

Limits on file sizes, archives, and archive member counts are configured through TOML or environment variables, not through `index` options. See [Configuration](CONFIGURATION.md).

### 2.5. Namespace, version, and revision

A document's logical identity is determined by the combination `source + uri + version`.

- `source` groups documents in a namespace. It is not an access control mechanism.
- `version` is an arbitrary string of up to 128 characters. For an explicit location without the `--version` option, the stored value is `""`.
- `revision` is an automatic counter of successive content changes within the same source, URI, and version combination. It is not set through a CLI option.
- The hash accounts for the title, processed content, and chunking results, rather than only the input file's raw bytes or its mtime.

Reimporting an identical active revision results in `unchanged`. A content change creates a new revision and deactivates the previous one. If the latest revision was inactive and the content being imported is identical, that revision may be reactivated without adding a new one.

Identical content under a different URI, in a different namespace, or with a different version value may be saved as a separate document. mdocs 0.1.1 does not globally deduplicate such documents.

### 2.6. Synchronization

```bash
mdocs index /docs --source homelab --version 1.0 --sync
```

Without `--sync`, the program adds and updates processed documents but does not deactivate documents merely because they have disappeared from the directory. With `--sync`, documents absent from the source after a **complete, error-free local scan** are marked inactive.

> **Important:** synchronization covers the entire source and version combination, not just the specified path. Use it for a full scan of a dedicated source. Do not apply it to an arbitrarily selected single file, subdirectory, or empty directory in a namespace containing other documents that should remain active.

```mermaid
flowchart LR
    A["Local scan<br/>--sync"] --> B{"complete = true?"}
    B -->|Yes| C["Deactivate missing URIs<br/>in source + version"]
    B -->|No| D["Do not deactivate<br/>missing documents"]
```

`--sync` does not physically delete old revisions, chunks, or embeddings. In web and sphinx modes, retrieved documents are updated, but deactivation of missing documents is deliberately disabled.

### 2.7. Embeddings during indexing

```bash
mdocs index /docs --source homelab --version 1.0 --embed
```

Backfill runs after indexing. It covers all missing embeddings for active chunks in the current database for the current endpoint and model, not just chunks belonging to the source that was indexed. It requires an available model service if any vectors are missing. Setting `MDOCS_EMBEDDING_MODEL` or enabling `MDOCS_SEMANTIC` alone does not trigger automatic backfill without `--embed`.

Backfill is a separate operation following document storage; a model service failure does not roll back completed indexing. See [embed](#6-embed--backfilling-embeddings).

### 2.8. Indexing report

Example response for a new document:

```json
{
  "source": "python",
  "version": "3.13",
  "added": 1,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `source` | string | Namespace of the indexed source. |
| `version` | string | Documentation label. |
| `added` | int | New documents or reactivated latest identical revisions. |
| `updated` | int | Documents for which another revision was saved. |
| `unchanged` | int | Documents whose active content has not changed. |
| `removed` | int | Documents deactivated by synchronization. |
| `errors` | array[string] | Recorded errors (up to 100 messages, up to 1000 characters each). |
| `complete` | bool | Whether the scan completed without errors and without further URLs remaining within the allowed scope after reaching the page limit. |

`complete: false` does not necessarily indicate a critical error. Reaching the page limit can leave an incomplete scan without any entries in `errors`, in which case the exit code is 0. If the report contains errors, the `index` exit code is 4 (unless the operation terminates earlier with an exception). Successfully saved documents remain in the database.

For multiple configured sources, a separate JSON object per source is written to stdout in sequence. If `--embed` is used, an additional object containing `embeddings_created` appears at the end. This is not a single JSON array. See [automation](#10-exit-codes-and-automation).

## 3. search — searching

### 3.1. Syntax

```text
mdocs search [OPTIONS] QUERY
```

`QUERY` (string, required) — a search phrase between 1 and 2000 characters long, containing at least one word that mdocs can tokenize.

| Option | Type | Default | Meaning |
| --- | --- | --- | --- |
| `--source NAME` | string | No filter | Restricts the search to one namespace. |
| `--version LABEL` | string | No filter | Restricts the search to the exact specified label. |
| `--limit N` | int | 10 | Maximum number of matches (chunks), from 1 to 100. |
| `--mode MODE` | string | `auto` | Search mode: auto, keyword, or hybrid. |
| `--max-output-tokens N` | int | `max_output_tokens` from configuration | Limits response size. Accepted range: 512–30000, further restricted by the global limit. |
| `--embedding-endpoint URL` | string | `embedding_url` from configuration | Overrides the full embedding service URL for the current query. |
| `--rerank-endpoint URL` | string | `rerank_url` from configuration | Overrides the full reranking service URL for the current query. |

### 3.2. Safe query syntax

The tutorial revealed an important case: if a query starts with `--`, the CLI parser may interpret it as an mdocs option, even if the entire text is enclosed in quotation marks.

Recommended syntax for mdocs 0.1.1:

```bash
mdocs search --source pdf-test --mode keyword -- "--prune --all"
mdocs search --source python --version 3.13 --mode keyword -- "PurePath.joinpath"
```

The `--` separator ends option parsing. All mdocs options must appear before it, and the query following it should be a single argument.

Keyword search does not treat the phrase as an exact string. The program extracts up to 64 tokens from the query (before removing duplicates), discarding punctuation, underscores, and other separators, and combines distinct words using OR. SQLite FTS5, the `porter unicode61` tokenizer, and BM25 ranking are used to evaluate matches. Raw FTS5 query syntax, such as the AND or NEAR operator, cannot be passed with the expectation that it will be interpreted as operators. Neither the option separator nor shell quotation marks enable EXACT matching.

### 3.3. Filtering

```bash
# All namespaces and all versions.
mdocs search --mode keyword -- "RAIDZ2"

# Only the specified namespace, all its versions.
mdocs search --source homelab --mode keyword -- "RAIDZ2"

# Only the specified namespace and version.
mdocs search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"

# All namespaces, but only documents without a version label.
mdocs search --version "" --mode keyword -- "RAIDZ2"
```

The `--source` and `--version` filters use exact text value matching (not prefix matching or wildcard patterns). If both filters are specified, both must be satisfied. Omitting `--version` does not automatically select the latest version: all active documents within the given scope are searched, regardless of their version value. An explicit `--version ""` selects only unlabeled documents.

Search covers active revisions only. Previous revisions remain accessible through `get`, but they do not appear in normal search results.

### 3.4. Search modes

| Mode | BM25 | Query embedding | Reranking |
| --- | --- | --- | --- |
| `keyword` | Yes | No | No |
| `hybrid` | Yes | Attempted regardless of the semantic setting | If rerank is true and candidates are available |
| `auto` | Yes | If semantic is true | If rerank is true and candidates are available |

BM25 runs in every mode. In hybrid mode and appropriately configured auto mode, the program also compares the query vector with the stored vectors of active chunks. RRF combines candidate lists based on their ranking positions. The optional reranker reorders selected passages based on the query content.

```mermaid
flowchart LR
    Q["Query"] --> K["BM25"]
    Q --> V["Embedding<br/>and vector comparison"]
    K --> R["RRF"]
    V --> R
    R --> T["Rerank (opt.)"]
    T --> O["Results"]
    K -->|keyword| O
    R -->|Without reranker| O
```

The diagram shows the logical path of a successful search; if model services fail, the program preserves available results.

`candidate_k` (40 by default) determines the number of ranking candidates: the program uses the greater of candidate_k and limit. In hybrid mode, the combined ranking list is restricted to that number before optional reranking. `--limit` restricts the final result, not the number of vectors compared in the database.

```bash
mdocs search --source homelab --version 1.0 --mode hybrid --limit 3 \
  -- "resilience against simultaneous drive failures"
```

This requires embeddings prepared for the correct model and an available endpoint to generate the query vector. If the embedding service fails, the program retains BM25 results; if the reranker is unavailable, it retains the previous ranking.

| `method` value | Interpretation |
| --- | --- |
| `bm25` | Full-text ranking. May also result from fallback when semantic search is unavailable or matching vectors are absent. |
| `rrf` | Ranking that combines available vector and full-text matches. It may include only vector candidates when BM25 finds no matches. |
| `bm25+rerank` | BM25 candidates have been evaluated by the reranker. |
| `rrf+rerank` | Candidates from RRF have been evaluated by the reranker. |

If embedding is unavailable and BM25 finds no matching words, an empty list may be the correct fallback result. Hybrid mode does not guarantee vector matches.

Endpoint options do not change model aliases. Overriding endpoints also affects the identification of stored embeddings: vectors generated for a different URL and model-name pair will not be used. Additionally, specifying `--rerank-endpoint` alone does not enable reranking. Enable it through `MDOCS_RERANK=true` or the corresponding TOML setting.

> The CLI administrator can override endpoint URLs for a single invocation. The `allowed_embedding_urls` and `allowed_rerank_urls` allowlists apply to endpoint overrides through the MCP tool, not to CLI options. Specify only trusted services: queries, document passages, and the configured API key may be sent to model endpoints.

### 3.5. Response

Example from local testing (identifiers and scores depend on the database contents):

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
      "snippet": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses [RAIDZ2] redundancy.",
      "score": 6.549223258,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

The snippet text has been shortened in this example for readability.

| Field | Type | Meaning |
| --- | --- | --- |
| `results` | array[object] | List of matches. |
| `returned` | int | Number of matches actually returned. |
| `truncated` | bool | Whether the size budget restricted the result list or snippet length. |

Fields of an individual result:

| Field | Type | Meaning |
| --- | --- | --- |
| `chunk_id` | int | Global chunk identifier. |
| `doc_id` | int | Identifier of a specific document revision, used by get. |
| `ordinal` | int | Zero-based chunk position within the revision; used as the offset for get. |
| `title` | string | Document title. |
| `heading` | string | Heading path for the passage; may be empty. |
| `source` | string | Namespace. |
| `uri` | string | Source address, such as a page URL, file URI, or archive member URI. |
| `version` | string | Documentation label. |
| `revision` | int | Document revision number. |
| `snippet` | string | Short excerpt of the content; in BM25, words matched in the text are highlighted with square brackets. |
| `score` | float | Score from the ranking method used. |
| `method` | string | Ranking method applied in the search. |

BM25 takes the title, heading, and text into account with weights of 3, 2, and 1, respectively. A match can therefore come from a chunk whose text does not contain the search term, if the term appears, for example, in the title. A snippet is not evidence that the returned passage is complete. To retrieve the full text of a specific chunk, use `get`.

Do not compare the numerical scores of BM25, RRF, and reranking as though they were the same measure. Version 0.1.1 does not provide a minimum relevance threshold option.

### 3.6. Output budget and no matches

The `--max-output-tokens` option does not use a model-specific tokenizer. It is a conservative data size limit expressed in UTF-8 bytes of the compact JSON representation (without the additional indentation used on stdout). The effective budget is the smaller of the supplied value and the configured `max_output_tokens` (6000 by default).

```bash
mdocs search --mode keyword --limit 10 --max-output-tokens 1500 -- "firewall"
```

If the result does not fit within the budget, the program may shorten a snippet or return fewer matches. `truncated: false` does not mean that no further matches exist in the database: the list may be restricted by `--limit`. Search does not have separate pagination options.

When there are no matches, the response:

```json
{
  "results": [],
  "truncated": false,
  "returned": 0
}
```

is valid JSON, with exit code 3. This code refers to the result list before the budget is applied; if the search found candidates but the budget was too small to return any, `returned` may be 0 despite exit code 0. A response limited by the budget will have `truncated: true`.

## 4. get — retrieving a document revision

### 4.1. Syntax

```text
mdocs get [OPTIONS] DOC_ID
```

`DOC_ID` (int, required, at least 1) — the document record identifier returned by search as `doc_id`, not a chunk identifier or revision number.

| Option | Type | Default | Meaning |
| --- | --- | --- | --- |
| `--offset N` | int | 0 | Position of the first chunk (ordinal), starting at 0. |
| `--char-offset N` | int | 0 | Character offset within the chunk selected by offset, starting at 0. |
| `--max-chunks N` | int | 20 | Maximum number of chunks returned, from 1 to 100. |
| `--max-output-tokens N` | int | `max_output_tokens` from configuration | Response budget between 512 and 30000, restricted by the global configuration, as with search. |

The command retrieves a specific document revision regardless of whether it is active. It does not accept additional source or version filters because the document identifier is unique within the selected database. A nonexistent DOC_ID produces an error.

### 4.2. Retrieving a chunk found by search

If search returns `doc_id: 3` and `ordinal: 10`, retrieve the corresponding passage as follows:

```bash
mdocs get 3 --offset 10 --max-chunks 1
```

Use values from your own results; identifiers depend on the database in use.

Example of a short document from testing (ID 91):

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
| `document` | object | Revision metadata: id, source, URI, title, version, revision, active, fetched_at. |
| `document.active` | int | 1 — active revision; 0 — inactive. |
| `document.fetched_at` | string | Time the revision was last saved or reprocessed, ISO 8601 in UTC. |
| `chunks` | array[object] | Content fragments with ordinal, heading, and text. |
| `chunks[].ordinal` | int | Chunk position within the revision. |
| `chunks[].heading` | string | Heading path. |
| `chunks[].text` | string | Full chunk text or a part of it, if restricted by the budget or char-offset. |
| `truncated` | bool | Whether more content remains to be read. |
| `next_offset` | int / null | Chunk position from which to continue; null means there is no further page. |
| `next_char_offset` | int | Position within the chunk from which to resume reading. |

### 4.3. Pagination

Large documents can be retrieved in parts in two ways:

- Limit the number of chunks with `--max-chunks`.
- Limit the response size with `--max-output-tokens`.

Use both values returned by the previous invocation: `next_offset` and `next_char_offset`. Offset refers to the ordinal, while char-offset counts characters, not bytes or model tokens.

For example, if the response for DOC_ID 3 ends with `truncated: true`, `next_offset: 11`, and `next_char_offset: 0`, run:

```bash
mdocs get 3 --offset 11 --char-offset 0 --max-chunks 1
```

If the last chunk was returned only partially, `next_offset` may point to the same chunk, and `next_char_offset` to a specific position within it. For an example result with next_offset equal to 11 and next_char_offset equal to 1200:

```bash
mdocs get 3 --offset 11 --char-offset 1200 --max-output-tokens 2000
```

`truncated: false` and `next_offset: null` indicate that reading from the specified position is complete. This does not mean that earlier chunks skipped with the offset option have been read. If offset is beyond the document's range, a document with an empty chunk list may be a valid response. A char-offset beyond the length of the selected existing chunk, or a budget too small for the metadata, produces an error.

### 4.4. Retrieving an inactive revision

If you know its `doc_id`, use `get` just as for a current revision. The command does not change the active status. mdocs 0.1.1 provides revision history through the MCP `document_history` tool; there is no separate history command in the CLI. See the [tutorial](TUTORIAL.md#115-document_history--revision-history) and the [MCP reference](MCP-REFERENCE.md).

## 5. sources — listing namespaces

```text
mdocs sources
```

There are no additional arguments or options specific to this command.

```json
[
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
]
```

Each entry corresponds to one `source + version` combination. The `documents` value is the number of active documents in that combination, not the number of revisions or chunks. The list is sorted by source and version. Namespaces without active documents are not returned.

`sources` shows the state stored in SQLite, not the list of `[[sources]]` definitions from the configuration file. Use `config show` to view source definitions. You may have a defined source that has not yet been indexed, or active documents added without defining a source in TOML.

Unlike the MCP `list_sources` tool, the CLI command returns the entire JSON array directly, without a result limit or the `offset` and `limit` parameters. An empty array is a valid result (exit code 0).

## 6. embed — backfilling embeddings

### 6.1. Syntax

```text
mdocs embed [OPTIONS]
```

| Option | Type | Default | Meaning |
| --- | --- | --- | --- |
| `--embedding-endpoint URL` | string | `embedding_url` from configuration | Overrides the full embedding endpoint URL for the current invocation. |

The command does not accept `--source` or `--version` filters. Backfill covers all active chunks in the current database for which no vector has been stored for the given model (the key is derived from the embedding_url and embedding_model pair). It processes them in batches of `embedding_batch` (16 by default). It does not require semantic to be set to true, but it does require a correctly configured and available endpoint if vectors are missing.

```bash
mdocs embed

mdocs embed --embedding-endpoint https://models.example.internal/v1/embeddings
```

The second example is intended for situations where that endpoint will also be used later for searches with the given model. Changing the URL affects the model key.

### 6.2. Response

In the actual test, mdocs created 360 embeddings:

```json
{
  "embeddings_created": 360
}
```

Repeating the command without changes to the database or model configuration:

```json
{
  "embeddings_created": 0
}
```

Zero is a valid result, not a service error. If there are no missing embeddings, no request is sent to the model.

Data is processed in batches, so an error in a later batch does not roll back previously stored vectors. After fixing the cause of the error, you can rerun `embed`; the program will backfill the missing vectors. There is no automatic fallback during backfill: if an exception occurs, the command exits with an error.

### 6.3. Changing the model or endpoint

A new embedding_url + embedding_model pair identifies a separate set of embeddings. Change the settings to the desired values and run `embed` again. There is no need to retrieve the documentation again or rebuild FTS5.

Previous vectors remain in the database. Replacing a model with different weights under the same name and URL is not detected automatically; use a distinct alias or URL to avoid mixing vector spaces. Changing only the reranker does not require regenerating embeddings.

## 7. serve — running the MCP server

### 7.1. Syntax

```text
mdocs serve [OPTIONS]
```

| Option | Type | Default | Meaning |
| --- | --- | --- | --- |
| `--transport TRANSPORT` | string | `stdio` | Available transports: stdio and streamable-http. |
| `--host HOST` | string | `http_host` from configuration (127.0.0.1) | Listen address in HTTP mode. |
| `--port N` | int | `http_port` from configuration (8080) | HTTP server port, from 1 to 65535. |

The container image runs `serve` by default. The server initializes the database if needed but does not automatically index configured sources. It exposes four read-only tools: search_docs, get_document, list_sources, and document_history. Indexing and administration remain CLI operations.

### 7.2. STDIO

```bash
mdocs serve --transport stdio
```

This transport is intended for running the program through an MCP client, such as MCP Inspector or ToolHive. The program receives MCP messages on standard input and returns them on standard output. When using the container as a child process, keep stdin open (`podman run -i`) and do not allocate a pseudo-TTY (-t). The host and port options have no practical use for STDIO connections.

### 7.3. Streamable HTTP

```bash
podman run --rm --name mdocs-http-test \
  -v "$HOME/mdocs-test/data:/data:z" \
  -p 127.0.0.1:18087:8080 \
  localhost/mdocs:0.1.1 \
  serve --transport streamable-http --host 0.0.0.0 --port 8080
```

MCP is available locally at `http://127.0.0.1:18087/mcp`. Port 8080 is the port inside the container, while 18087 is the published host port. The server uses stateless Streamable HTTP transport with JSON responses.

> The MCP endpoint in mdocs 0.1.1 does not provide built-in client authentication. Do not expose it without access controls. Default DNS rebinding protection permits local hostnames and addresses; custom hosts and origins must be configured using the corresponding lists in the configuration. `MDOCS_API_KEY` is the key for outgoing requests to model services, not an authentication token for MCP clients.

For more information, see the [MCP reference](MCP-REFERENCE.md) and [Deployment](DEPLOYMENT.md).

## 8. db — database administration

```text
mdocs db COMMAND [ARGS]...
```

All subcommands operate on the effective `db_path` value. An alternative database can be selected by setting `MDOCS_DB_PATH`; there is no `--db-path` option in CLI 0.1.1. Database operations initialize the schema if the database file or schema does not exist. The index, search, get, sources, embed, and serve commands do the same. Therefore, these commands are not suitable for simply checking whether a path points to a previously created database.

### 8.1. db init

```bash
mdocs db init
```

Creates the parent directory if needed, initializes the SQLite schema, and enables WAL. For an existing database, it checks the schema version. It does not remove existing data or perform migrations between unsupported schema versions.

Text response:

```text
/data/mdocs.sqlite3
```

There are no additional command-specific options.

### 8.2. db stats

```bash
mdocs db stats
```

Example response from the actual test database:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `active_documents` | int | Number of active revisions, i.e. current documents. |
| `revisions` | int | Total number of active and inactive revisions. |
| `chunks` | int | Number of all stored chunks, including those from inactive revisions. |
| `embeddings` | int | Number of all stored vectors, across all models and revisions. |

The embedding count may be smaller than, equal to, or greater than the chunk count. There may be chunks without vectors, or several vectors from different models for one chunk. These statistics do not indicate whether all active chunks have embeddings for the currently selected model.

There are no additional command-specific options.

### 8.3. db backup

```text
mdocs db backup DESTINATION
```

`DESTINATION` (string/path, required) — path to a new SQLite database backup file.

```bash
mdocs db backup /data/mdocs-backup.sqlite3
```

The copy is created using the SQLite backup mechanism; this operation can run while the server is active. The destination file must not already exist. The command creates the required parent directory and prints the destination path on success.

The backup includes the entire database (revisions, chunks, FTS5, and embeddings), but not the separate TOML file, certificates, or original documents. Back those up separately if they are needed to reproduce data acquisition and configuration. When running in a container, write the backup to a mounted persistent directory.

Example of retrieving statistics from a backup without switching the running server's database:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup.sqlite3 \
  localhost/mdocs:0.1.1 db stats
```

### 8.4. db rebuild

```bash
mdocs db rebuild
```

Rebuilds the SQLite FTS5 full-text index from the stored chunks table. Returns the message:

```text
FTS5 rebuilt
```

It does not retrieve documents again, perform chunking, regenerate embeddings, or remove inactive revisions. There are no additional command-specific options.

Use it when a full-text index inconsistency has been confirmed, when a data repair or migration requires rebuilding the index, or for diagnostic purposes on a copy of the database. A rebuild is not routinely required after indexing, synchronization, backfill, or a successful backup: SQLite triggers keep FTS5 up to date.

For details on the schema, WAL, backups, and restoration procedures, see [Database](DATABASE.md).

## 9. config — configuration

```text
mdocs config COMMAND
```

### 9.1. config init

```bash
mdocs config init
```

Creates a sample TOML file in the selected location. It does not overwrite an existing file; repeating the invocation for the same path results in a FileExistsError. On success, it prints the path, such as `/data/config.toml`.

To create a different file:

```bash
mdocs --config /data/alternative.toml config init
```

The command does not initialize the database. The sample TOML contains addresses from the original development environment and commented-out sample source definitions. Adapt them to your own services. Do not store actual API keys in the repository.

### 9.2. config show

```bash
mdocs config show
```

Returns JSON with the effective settings derived from configuration options, environment variables, and defaults. A non-empty `api_key` is masked as `**********`. If it has not been set, the field is an empty string. Other values, including service addresses, are visible; review them before sharing the response.

Optional arguments specific to a command, such as `index --extract-endpoint`, may further override selected values for that invocation. A separate `config show` invocation does not display such one-time changes from an earlier process.

When diagnosing a running container:

```bash
podman exec mdocs-http-test mdocs config show
```

This command reads the settings in a new process inside the container; it does not update the running server or separately report its one-time startup options. Changes to the host environment after the container starts are not automatically passed to the already running process.

For the complete list of parameters, environment variables, and constraints, see [Configuration](CONFIGURATION.md).

## 10. Exit codes and automation

### 10.1. Exit codes

| Code | Meaning |
| ---: | --- |
| 0 | Successful command execution, including a valid report with no changes. Also help, version display, an empty sources result, or embed with no missing vectors. |
| 1 | Exception or execution error, e.g. an invalid option, unsupported mode, no matching source, nonexistent DOC_ID, existing backup destination file, or service failure during embed. |
| 3 | search found no matches; it returns valid JSON with an empty list. |
| 4 | index completed source processing with errors in the reports. Some documents may have been saved successfully. |

Invoking the program without a command (e.g. `mdocs`) or invoking a command group alone (e.g. `mdocs db`) displays help but exits with code 1 in the tested environment. Explicit `--help` exits with code 0.

Version 0.1.1 also catches ClickException exceptions and propagates their exit code. Do not assume that all syntax errors are reported as code 2 (as in some other Click-based programs). In the tested mdocs 0.1.1 environment, invalid options and out-of-range values produced code 1. Other codes may originate from Podman, the shell, or process interruption, for example.

Exit code 0 from `index` means completion without recorded errors; the report may still contain `complete: false` if the page limit was reached. Conversely, exit code 4 does not mean previously saved documents have been rolled back.

### 10.2. Standard output and logs

Commands that return JSON write it to stdout. Program warnings and logs are directed to stderr. Do not merge stderr into stdout before passing the response to a JSON parser.

```bash
mdocs search --mode keyword -- "RAIDZ2" | jq '.results'
```

In this example, the status of the entire pipeline may default to the status of jq rather than mdocs. In Bash, you can use `set -o pipefail` or capture the command's status separately. Remember that code 3 does not indicate a search failure.

When automating searches, distinguish between no matches and errors:

```bash
if result=$(mdocs search --source homelab --mode keyword -- "RAIDZ2"); then
  printf '%s\n' "$result" | jq '.results'
else
  rc=$?
  case "$rc" in
    3) printf '%s\n' "No matches" ;;
    *) printf 'mdocs failed (exit %s)\n' "$rc" >&2; exit "$rc" ;;
  esac
fi
```

When automating the indexing of multiple sources or using `--embed`, stdout may contain several consecutive JSON objects. You can process them using `jq -s`, which collects all objects into one array. Example report from a single invocation — writing the response to a file helps preserve the mdocs exit status:

```bash
rc=0
mdocs index /docs --source homelab --version 1.0 > index-report.json || rc=$?

if [ "$rc" -eq 0 ] || [ "$rc" -eq 4 ]; then
  jq -s '.' index-report.json
else
  printf 'mdocs failed (exit %s)\n' "$rc" >&2
fi
printf 'Index exit code: %s\n' "$rc" >&2
```

With code 4, inspect every errors and complete field. With code 0, checking complete also distinguishes a full scan from a scan restricted by max_pages. Your script should decide whether it accepts partial results; do not assume there is a transaction spanning the entire index invocation.

## 11. CLI capabilities in version 0.1.1

| Operation | Availability |
| --- | --- |
| Indexing an explicit file, directory, URL, or configured source | `index` |
| Filtering active documents | `search` |
| Retrieving a specific revision by ID, including an inactive one | `get` |
| Listing active namespaces and versions | `sources` |
| Listing full revision history by document ID | MCP document_history tool; no separate CLI command |
| Physically removing an entire namespace | No dedicated command |
| Physically removing old revisions (prune) | No dedicated command |
| Exact search (EXACT) | No dedicated mode |
| Automatically suggesting allowed-path values | No dedicated CLI feature |
| Restoring a full backup | Administrative procedure; no `db restore` |
| Initialization, statistics, backup, and FTS5 rebuild | `db init`, `db stats`, `db backup`, `db rebuild` |

Do not use nonexistent commands or manual SQL to work around these limitations without first understanding the schema, index consistency requirements, and backup procedure. Planned enhancements are described in the [Roadmap](ROADMAP.md).

---

This document is based on the mdocs 0.1.1 source code, CLI help, and local testing. Example identifiers, scores, and counters depend on the database; they are not fixed values expected for every run.
