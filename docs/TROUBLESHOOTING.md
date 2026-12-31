[Back to README](../README.md)

# Troubleshooting — mdocs 0.1.1

This document helps identify the stage at which a problem occurred: starting the container, loading configuration, indexing, searching, MCP communication or using external services.

The examples are based on the behavior of `mdocs 0.1.1`, its source code and tests performed while preparing the documentation. Some messages depend on library versions, the runtime environment or the external server's response.

## Table of contents

- [1. Where to start](#1-where-to-start)
- [2. Container and data directory](#2-container-and-data-directory)
- [3. Configuration](#3-configuration)
- [4. Indexing documentation](#4-indexing-documentation)
- [5. Search and result quality](#5-search-and-result-quality)
- [6. Embedding and reranking services and TLS](#6-embedding-and-reranking-services-and-tls)
- [7. MCP connection and client integration](#7-mcp-connection-and-client-integration)
- [8. Document retrieval and revision history](#8-document-retrieval-and-revision-history)
- [9. SQLite database](#9-sqlite-database)
- [10. Preparing an issue report](#10-preparing-an-issue-report)

## 1. Where to start

Do not begin troubleshooting by rebuilding the database, reindexing all documentation or changing models. First perform a simple full-text search and compare its result with the MCP server response.

| Symptom | What to check first |
| --- | --- |
| `Permission denied` during initialization | Data directory ownership and permissions, SELinux context — [section 2](#2-container-and-data-directory) |
| Settings differ from TOML | Environment variables, configuration path — [section 3](#3-configuration) |
| `complete: false`, indexing errors | Source, limits, selected extraction mechanism — [section 4](#4-indexing-documentation) |
| `returned: 0` | Database contents, filters and search mode — [section 5](#5-search-and-result-quality) |
| `method: "bm25"` instead of the expected `rrf+rerank` | Model configuration, existing embeddings and connectivity — [section 6](#6-embedding-and-reranking-services-and-tls) |
| `HTTP 401`, TLS error | Authentication or certificates for the specific service — [section 6](#6-embedding-and-reranking-services-and-tls) |
| Unable to connect to MCP or missing tools | Address, transport, proxy and client permissions — [section 7](#7-mcp-connection-and-client-integration) |
| Incomplete document contents | Response budget and pagination — [section 8](#8-document-retrieval-and-revision-history) |
| SQLite error | Database path, permissions and file integrity — [section 9](#9-sqlite-database) |

```mermaid
flowchart TD
    A["Symptom"] --> B{"Local keyword<br/>search works?"}
    B -->|No| C["Configuration, database,<br/>indexing and filters"]
    B -->|Yes| D{"Direct MCP<br/>client works?"}
    D -->|No| E["Transport, address,<br/>port, HTTP Host"]
    D -->|Yes| F{"Issue involves<br/>hybrid / rerank?"}
    F -->|Yes| G["Models, embeddings,<br/>TLS and network"]
    F -->|No| H["MCP gateways, AI client,<br/>tool calls"]
```

Passing one test narrows the investigation but does not establish that all remaining features work correctly.

### 1.1. Preparing diagnostic commands

The examples assume a rootless Podman environment with directories prepared according to [Deployment](DEPLOYMENT.md). Adjust paths and container names to your environment.

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.1
export MDOCS_TOOLS_IMAGE=localhost/mdocs-tools:0.1.1
export DATA_DIR="$HOME/mdocs/data"
export DOCS_DIR="$HOME/mdocs/docs"

mdocs_local() {
  podman run --rm --network none \
    -v "$DATA_DIR:/data:z" \
    "$MDOCS_IMAGE" "$@"
}
```

The `mdocs_local` function is suitable for local `keyword` searches, retrieval and database administration. Do not use it for operations requiring access to Tika, model services or external HTTP(S) sources.

If the server is already running, the function starts a **separate** container with access to the same data directory. This assumes the directory contains the correct configuration and database.

```bash
mdocs_local --version
mdocs_local config show
mdocs_local db stats
mdocs_local sources
```

Check `db_path`, the number of active documents and the expected `source` and `version` pair first. In the container image, the default database is `/data/mdocs.sqlite3`.

### 1.2. Control test

If you followed the deployment example using the `network.md` document:

```bash
mdocs_local search \
  --source networking \
  --version 1.0 \
  --mode keyword \
  --limit 3 \
  -- "firewall"
```

Expect a result with `method: "bm25"`. For an existing database, select a term known to occur in a particular document.

Pay attention to two independent outputs: the JSON content on standard output and the process exit status.

```bash
mdocs_local search --mode keyword -- "firewall"
echo "Exit status: $?"
```

| CLI exit code | Meaning |
| --- | --- |
| `0` | Command completed successfully |
| `1` | Execution error, such as invalid configuration |
| `2` | Command syntax error reported by the CLI parser |
| `3` | Search found no candidates |
| `4` | Indexing completed with errors in the source report |

Code `3` does not indicate database failure. The equivalent MCP call returns an empty result list, normally with `isError: false`. Code `4` does not imply an automatic rollback of documents successfully stored before the error occurred.

### 1.3. Logs and diagnostic image

Additional CLI logging can be enabled by placing the global `--verbose` (or `-v`) option before the command name:

```bash
mdocs_local --verbose search --mode keyword -- "firewall"
```

For a running server, check the logs of the relevant process:

```bash
podman logs --tail 100 mdocs-standalone
# or, for ToolHive:
thv logs mdocs
```

The base image may not contain tools such as `curl`, `jq` or `sqlite3`. For network and database diagnostics, use the optional image built from `Containerfile-tools`. Start it as a separate container with the same network configuration or in the appropriate network namespace of the container being investigated.

> Diagnostic logs may contain service addresses, document names and response fragments. Remove private data and credentials before sharing them.

## 2. Container and data directory

### 2.1. Permission denied

An actual error encountered while preparing a new directory:

```text
ERROR mdocs.cli: PermissionError: [Errno 13] Permission denied: '/data/config.toml'
```

The application inside the image runs as UID/GID `10001:10001`. Under the default rootless Podman mapping, a directory created by the host user may appear to belong to UID `0` inside the container. Host-user write access does not therefore imply write access for the `mdocs` process.

Check the actual mapping:

```bash
podman unshare stat -c '%n | UID=%u GID=%g | permissions=%a' "$DATA_DIR"
```

Example before correction:

```text
/home/user/mdocs/data | UID=0 GID=0 | permissions=755
```

For a newly created data directory, run:

```bash
podman unshare chown 10001:10001 "$DATA_DIR"
podman unshare stat -c '%n | UID=%u GID=%g | permissions=%a' "$DATA_DIR"
```

Expected result:

```text
/home/user/mdocs/data | UID=10001 GID=10001 | permissions=755
```

If the directory already contains files, check their ownership as well. Changing only the directory owner does not automatically correct permissions on the existing database and configuration. Where justified, change the ownership of those files as well after stopping processes that use them and making a backup.

Do not recursively change the ownership of your home directory, use `chmod 777` or run the application as `root` to resolve this problem.

### 2.2. SELinux and directory mounts

Once file ownership is correct, the next item to check is the SELinux context.

```bash
ls -ldZ "$DATA_DIR" "$DOCS_DIR"
```

In an environment with active SELinux, when the data directory is mounted in both the server and a separate administrative container, use `:z` when mounting it. For source documents, also add `:ro`:

```bash
-v "$DATA_DIR:/data:z"
-v "$DOCS_DIR:/docs:ro,z"
```

These lines are options for `podman run`, not separate commands. On systems without active SELinux, `:z` is unnecessary. A correct SELinux context and correct UID/GID permissions are independent requirements.

If the error persists, inspect the mounts in the output of `podman inspect` and check whether the directory was mounted read-only. Do not publish the complete inspection output because it may contain variables with API keys.

### 2.3. Checking from inside the container

```bash
podman run --rm --network none \
  --entrypoint /bin/sh \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" \
  -c 'id; ls -ld /data; ls -l /data; test -w /data && echo writable'
```

Expect UID `10001` and the message `writable`. If the directory is writable but reading a particular file still fails, inspect the permissions of that file.

With rootless Podman, run commands under the account that owns the container environment. Running Podman as the system administrator may refer to a different image store and different containers.

## 3. Configuration

### 3.1. The program does not use the expected configuration

In the container image, `MDOCS_CONFIG=/data/config.toml` specifies the configuration path, and `MDOCS_DB_PATH=/data/mdocs.sqlite3` specifies the database path.

Settings precedence:

```mermaid
flowchart LR
    A["Explicit CLI option"] --> B["MDOCS_* variable"]
    B --> C["TOML value"]
    C --> D["Default value"]
```

The arrows lead from highest to lowest priority. A CLI option takes precedence if it exists for the particular parameter and was supplied.

```bash
mdocs_local config show
podman exec mdocs-standalone mdocs config show
```

Compare the two results. The second refers to the existing container and inherits its environment, but starts a new `mdocs` process. It does not prove that the running server process loaded the latest file version or uses exactly the same CLI arguments.

When using a different configuration file, the global `--config` option must appear before the command, for example:

```bash
mdocs --config /data/alternative.toml config show
```

Changing server configuration requires restarting the server. An ordinary documentation update in the same database does not require a restart.

### 3.2. Empty environment variables

The mere presence of an environment variable can override the corresponding TOML parameter.

| Variable | Effect of setting an empty value |
| --- | --- |
| `MDOCS_API_KEY=""` | Empty key; requests to model services do not receive the Bearer header from TOML configuration |
| `MDOCS_SEMANTIC=""` | Boolean value validation error |
| `MDOCS_CANDIDATE_K=""` | Numeric value validation error |
| `MDOCS_SOURCES=""` | Configuration list parsing error, not a valid empty list |
| `MDOCS_SOURCES='[]'` | Valid empty list, replacing all `[[sources]]` definitions |

If the configuration should come from TOML, remove unnecessary overrides (`unset` for variables in the current shell). Also remove them from container creation parameters, environment files or service configuration, then restart the container.

Example of checking whether a key is configured without displaying its value:

```bash
podman exec mdocs-standalone mdocs config show | jq '{
  semantic,
  rerank,
  embedding_model,
  rerank_model,
  ca_bundle,
  api_key_configured: ((.api_key // "") | length > 0)
}'
```

The result `api_key_configured: true` only indicates that the new process loaded a non-empty key. It does not confirm the validity or permissions of that key.

### 3.3. TOML errors and missing sources

Common causes include:

- repeating a TOML key rather than replacing its earlier value;
- placing global parameters after a `[[sources]]` header, so they become part of the source definition;
- a value outside the permitted range or an incorrect type;
- a typo in a parameter name;
- running `mdocs index` without an explicit location when no matching sources are defined in the configuration.

A typical message for the last case:

```text
ValueError: no matching configured source; provide a location or edit config
```

Inspect the `sources` list in `config show`. The `sources` command, in contrast, displays documents already present in the database, not TOML definitions waiting to be indexed.

Do not rerun `config init` to correct an existing configuration. The command deliberately does not overwrite an existing file.

See [Configuration](CONFIGURATION.md).

## 4. Indexing documentation

### 4.1. Interpreting the report

```json
{
  "source": "networking",
  "version": "1.0",
  "added": 0,
  "updated": 0,
  "unchanged": 1,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

Such a report does not mean indexing is broken. In this example the document was processed again, but its resulting contents and chunk boundaries match the stored revision.

| Field | What to check |
| --- | --- |
| `added` | Whether a new document was stored or the latest inactive revision with identical contents was reactivated |
| `updated` | Whether a new revision was created |
| `unchanged` | Whether the document was already active and the extraction and chunking results did not change |
| `removed` | Whether complete local synchronization marked missing documents inactive |
| `errors` | Specific reasons for errors; the report limits the number and length of messages |
| `complete` | Whether scanning finished without detected errors or eligible addresses remaining beyond the page limit |

Evaluate the report together with the exit status. For example, `complete: false` can result from the page limit even when the `errors` list is empty.

### 4.2. A file was not indexed or a change is not visible

Check whether:

- the source file is available at its path inside the container, e.g. `/docs/network.md`, rather than only at a host path;
- the file extension and selected indexing method are supported;
- the file contains text that can be extracted correctly;
- the same `source` and `version` pair and URI were used;
- the client and indexing process use the same physical database;
- the file was changed concurrently during indexing.

```bash
podman run --rm --network none \
  --entrypoint /bin/sh \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  -c 'ls -la /docs'
```

Reindexing a local document:

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/network.md --source networking --version 1.0
```

Changing the namespace, `version` or URI may create a separate document instead of a new revision.

### 4.3. File, archive and download limits

| Parameter | Default value | Purpose |
| --- | ---: | --- |
| `max_download_bytes` | `33554432` (32 MiB) | Limit for reading a single input and HTTP response, including extraction and model responses |
| `max_archive_bytes` | `134217728` (128 MiB) | Limit for expanded archive contents and Sphinx inventory decompression |
| `max_archive_members` | `2000` | Limit on archive entries |
| `timeout` | `30.0` s | HTTP operation timeout used by the network client |

Messages may include `input exceeds ... bytes`, `HTTP response exceeds ... bytes`, `archive expansion limit exceeded` or `archive member too large`.

Do not increase all limits at once. Determine whether the input, expanded data, individual entry or service response exceeded its limit. Regardless of their size, archives with prohibited paths, duplicate entry names or disallowed entry types may be rejected.

See [Global parameters](CONFIGURATION.md#3-global-parameters) and the [Tutorial](TUTORIAL.md).

### 4.4. HTTP(S) pages and Sphinx

If fewer documents were indexed than expected, check `kind`, `allowed_paths`, `max_pages` and `max_depth`.

- `kind = "web"` retrieves the starting URL and discovered links within the allowed scope.
- `kind = "sphinx"` additionally reads the `objects.inv` inventory in Sphinx v2 format.
- Empty `allowed_paths` means an automatically determined source path prefix. It does not authorize indexing other hosts.
- A redirect outside the allowed scope may cause an error.
- An inventory entry may appear in the database without the full contents of the relevant page if the page was not retrieved or the object's contents were not found.

If a retrieved passage contains:

```text
Inventory entry only; retrieve linked source for full documentation.
```

this is not an SQLite read error. It means information from the inventory was stored without the full object contents. Adjust the indexing scope or limits after checking the source address.

For a website scan, `complete: true` does not guarantee that all documents available on that website have been retrieved.

### 4.5. PDF and Office extraction through Apache Tika

If Markdown indexing works but PDF indexing does not, check the availability and address of the Tika service. `--network none` prevents connections to Tika.

`mdocs 0.1.1` sends the file contents using HTTP `PUT` to the complete `tika_url`. It expects a text response. It does not send the `api_key` intended for models.

In a diagnostic environment with access to the service and a mounted test PDF:

```bash
export MDOCS_TIKA_URL="http://tika.example.invalid:9998/tika"

curl -fsS --max-time 30 \
  -X PUT \
  -H 'Accept: text/plain' \
  -H 'Content-Type: application/pdf' \
  --data-binary @/docs/sample.pdf \
  "$MDOCS_TIKA_URL" > /tmp/extracted.txt

wc -c /tmp/extracted.txt
```

Replace the example address and filename with actual values. Perform the test from the environment in which the indexing process runs, not merely from a host with different network connectivity.

If Tika returns poorly structured text, inspect the extraction result before changing `chunk_chars`. A scanned PDF may not contain a text layer, and OCR availability depends on the Tika service configuration. The program does not independently perform OCR or reconstruct the PDF page layout.

Setup and testing instructions: [Tutorial — PDF and Office via Apache Tika](TUTORIAL.md#7-pdf-and-office-via-apache-tika).

### 4.6. A document was deleted from the source but remains in the database

Regular `index` adds and updates documents; it does not mark missing documents inactive. For local sources, use `--sync`, provided a complete scan finishes without errors.

**Caution:** synchronize the complete location corresponding to a particular `source` and `version` pair, not just an individual file selected from a larger namespace. The program compares discovered URIs with active documents in that pair. An overly narrow scope may mark other documents inactive.

Synchronization does not physically delete revisions from the database. In `web` and `sphinx` modes, automatic deactivation of missing remote documents is disabled.

## 5. Search and result quality

### 5.1. An empty result is not necessarily an error

```json
{
  "results": [],
  "truncated": false,
  "returned": 0
}
```

Check in order:

1. Whether `db stats` shows active documents.
2. Whether `sources` contains the correct `source` and `version` pair.
3. Whether a known phrase returns a result in `keyword` mode.
4. Whether omitting the filters produces a result.
5. Whether the client is using the correct database and MCP server.

The `version` filter is arbitrary text, such as `1.0`, `rolling` or `stable`. Omitting the filter searches all available versions rather than selecting the latest one. An empty string `""` is a specific filter value, not removal of the filter.

In an MCP tool call, omit `source` or `version`, or supply `null`, to disable the corresponding filter. In the diagnostic client, use `/source *` and `/version *`.

### 5.2. Keywords versus query meaning

Example from the tests: a document contains the sentence `The HDD pool uses RAIDZ2 redundancy.`, while the user searches for `resilience against simultaneous drive failures`.

First test:

```bash
mdocs_local search --mode keyword -- "RAIDZ2"
```

Second test:

```bash
mdocs_local search --mode keyword -- "resilience against simultaneous drive failures"
```

The second query may not return the relevant document because BM25 evaluates terms present in the index. It does not translate queries or independently recognize all synonyms.

In `mdocs 0.1.1`, a full-text query is split into at most 64 terms before duplicates are removed. Terms are joined with `OR`, and the index uses the SQLite FTS5 tokenizer `porter unicode61`.

If you are searching for command syntax containing options starting with `--`, separate the query from CLI options:

```bash
mdocs_local search --mode keyword -- "--prune --all"
```

Shell quoting and the `--` separator prevent the CLI from interpreting the query as options. They do not enable literal-string matching in the FTS5 index.

### 5.3. Too many results from one document

A search result represents a `chunk`, not a unique document. A single large PDF may occupy several or all positions in a response.

- `doc_id` identifies a document revision.
- `chunk_id` identifies a passage in the database.
- `ordinal` specifies the passage order within that revision.

The program does not automatically group results by document or deduplicate content across namespaces or versions. Narrow your query, apply filters or group responses by `doc_id` on the client side.

### 5.4. Results have low relevance despite working reranking

`score` is a ranking value specific to the selected method, not a universal confidence measure. Do not directly compare scores from `bm25`, `rrf` and `rrf+rerank`.

In `mdocs 0.1.1`, there is no automatic minimum relevance threshold that discards weak vector or reranking matches. When requesting `limit = 3`, you may receive one highly relevant result and two weak ones. The client should inspect the contents rather than treating every result as a correct answer.

Increasing `candidate_k` does not guarantee better results. Its default value is `40`.

```mermaid
flowchart LR
    A["BM25<br/>max. k"] --> C["RRF<br/>max. k"]
    B["Vectors<br/>max. k"] --> C
    C --> D["Reranker<br/>max. k"]
    D --> E["limit + response<br/>budget"]
```

The diagram represents successful hybrid search with reranking enabled. `k = max(candidate_k, limit)`. With `candidate_k = 25` and `limit = 3`, each search can supply up to 25 candidates; after RRF fusion, at most 25 remain, not 50. Only those passages are sent to the reranker, which reassesses their order. The client receives up to 3 results, further constrained by the response budget.

An excessively large value increases computational cost and reranker request size. Actual document-count and token limits depend on the particular model service. If reranking fails, the program preserves the pre-reranking order.

See [Search configuration](CONFIGURATION.md#6-search-and-parameter-tuning).

## 6. Embedding and reranking services and TLS

### 6.1. The expected method was rrf+rerank, but the result contains bm25

An actual message from one of the tests:

```text
WARNING mdocs.retrieval: Semantic retrieval unavailable (ConnectError); using BM25
```

This means vector search encountered an exception. The program continues with BM25 candidates. If the query does not match document terms, the response may be empty.

When reranking fails, you may also see, for example:

```text
WARNING mdocs.retrieval: Reranking unavailable (ConnectError); preserving rrf order
```

| Setting / mode | Behavior |
| --- | --- |
| `mode = "keyword"` | No connections to model services |
| `mode = "auto"`, `semantic = false` | No attempt at vector search |
| `mode = "hybrid"` | Vector search is attempted even with `semantic = false` |
| `rerank = true` | Reranking of available candidates is attempted in `auto` or `hybrid` mode |
| `rerank = false` | No reranking |

Start by checking `config show`, availability of the correct endpoints and the presence of compatible embeddings. If `keyword` mode works, do not begin troubleshooting by rebuilding FTS5.

### 6.2. Distinguishing two types of authentication

An environment using a LiteLLM gateway may contain two independent connections requiring a key.

```mermaid
flowchart LR
    A["Client"] -->|"Client key"| B["LiteLLM<br/>MCP REST"]
    B --> C["mdocs MCP"]
    C -->|"api_key / MDOCS_API_KEY"| D["Embedding or<br/>reranking service"]
```

The first key allows the client to call a tool through the gateway. The second is used by `mdocs` when calling model services. They may originate from the same gateway, but serve different roles.

If a call through LiteLLM returns `HTTP 401`, first test `list_sources` using the same address and client key. This tool does not use models. If it also receives `401`, generating embeddings is not the appropriate fix.

If `list_sources` works but hybrid search does not produce the expected results, proceed to checking access to the model endpoints.

In one test, an authentication error was caused by an invisible control character introduced while copying the key. If in doubt, retrieve the key from a trusted source and enter it again without displaying it in the terminal.

### 6.3. TLS and unavailable services

A `ConnectError` does not uniquely identify the cause. It may result from DNS, connection refusal, outbound traffic isolation or a TLS issue.

For a private CA, use a correct bundle of certificates trusted by the client. In `mdocs 0.1.1`, the `ca_bundle` parameter creates a TLS context that uses the specified file as its source of trusted certificates. If the application also needs to access public HTTPS services, include the required public CAs in that bundle.

Example TOML:

```toml
ca_bundle = "/data/ca-bundle.crt"
```

Check whether the file exists and is readable inside the container. The service address must match the names in its certificate. Do not resolve the problem by disabling TLS verification (e.g. using `curl -k`).

With ToolHive, check the outbound traffic profile. The proxy listening address `--host` does not configure model connections made by the container. The `none` profile in the described local deployment did not permit connections to model services. If they are required, use an appropriate profile specifying the hosts and ports.

See [Deployment](DEPLOYMENT.md#62-network-access-in-toolhive) and [Configuration](CONFIGURATION.md#5-optional-services-tls-and-api-key).

### 6.4. Direct tests of the embedding model and reranker

Perform these tests from the network environment in which the application actually connects to the services. The following commands require `curl`, `jq` and Bash. Replace the example address with the actual URL.

```bash
export EMBEDDING_URL="https://ai.example.invalid/v1/embeddings"
export RERANK_URL="https://ai.example.invalid/rerank"

read -rsp "Model API key: " MODEL_API_KEY
echo
```

`read -rsp` does not display the characters being entered. A key entered this way does not appear as a separate command in shell history. Do not enable shell tracing with `set -x` during testing. In a shared environment, remember that the expanded header value may be visible in process arguments.

Embedding:

```bash
curl -fsS --max-time 30 \
  --cacert /data/ca-bundle.crt \
  -X POST "$EMBEDDING_URL" \
  -H "Authorization: Bearer $MODEL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-Embedding-0.6b",
    "input": ["resilience against simultaneous drive failures"]
  }' | jq '{
    model,
    count: (.data | length),
    dimensions: (.data[0].embedding | length),
    error
  }'
```

Adjust model names and the `--cacert` option for your environment (when using a trusted public CA and the system certificate bundle, `--cacert` can be omitted). If the service does not require a key, omit the `Authorization` header.

Example result consistent with the test performed:

```json
{
  "model": "Qwen3-Embedding-0.6b",
  "count": 1,
  "dimensions": 1024,
  "error": null
}
```

Reranking:

```bash
curl -fsS --max-time 30 \
  --cacert /data/ca-bundle.crt \
  -X POST "$RERANK_URL" \
  -H "Authorization: Bearer $MODEL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-Reranker-4b",
    "query": "resilience against simultaneous drive failures",
    "documents": [
      "The firewall controls network traffic.",
      "The HDD pool uses RAIDZ2 redundancy.",
      "Python is a programming language."
    ],
    "top_n": 3
  }' | jq '.results'
```

In the test, the highest score was assigned to the document with `index = 1` (the second array element, concerning RAIDZ2). Exact `relevance_score` values depend on the model and its configuration.

When using pipelines with `jq`, use `set -o pipefail` in Bash so a `curl` failure is not masked by the last process's exit status. For HTTP errors, omit `-f` and remove `jq` filtering if it makes the message difficult to read. Status `401` generally indicates an authentication problem, `403` may indicate insufficient access, and `404` may indicate an incorrect address or model name; interpret them together with the response body from the particular service.

```bash
unset MODEL_API_KEY
```

A successful `curl` test does not yet confirm that the MCP server loaded these exact settings. Next, run a CLI test inside the application container, `mdocs search --mode hybrid -- ...`, using the actual query and filters. Finally, repeat the same test through MCP.

### 6.5. Missing or incompatible stored embeddings

Enabling `semantic = true` and setting `embedding_url` and `embedding_model` does not itself create vectors.

To generate missing embeddings for active chunks:

```bash
podman run --rm \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" embed
```

The command requires access to the configured embedding service. After indexing later documents, repeat it or use `--embed` in the `index` command.

Vectors are identified by `model_key`, calculated from the complete `embedding_url` and `embedding_model` name. Search also checks vector dimensions.

| Change | Effect |
| --- | --- |
| Different embedding model name | New embeddings required |
| Different embedding URL | Different `model_key`, even if the service uses the same model |
| Different model weights under the same name and URL | The program may not detect the change; change the alias or URL and generate embeddings under the new key |
| Different reranker | Regenerating embeddings is not required |

Equal dimensionality does not guarantee compatibility between vectors from two models. `embed` fills in missing records for a particular model key; it does not automatically regenerate all existing vectors.

The `embeddings` count from `db stats` includes all stored records, including those for inactive revisions and other model keys. It does not by itself establish vector completeness for the current configuration.

See [Database](DATABASE.md) and [Architecture](ARCHITECTURE.md).

## 7. MCP connection and client integration

### 7.1. Unable to connect to the server

In the test, the diagnostic client reported the following when attempting to connect to the wrong address:

```text
Connection or MCP error: unhandled errors in a TaskGroup (1 sub-exception)
```

This is a generic client-library message, not a precise diagnosis. Check the address and port first.

```bash
podman ps
podman port mdocs-standalone
ss -ltn | grep ':8080'
```

Then use the repository client:

```bash
uv run python examples/mcp_client.py 127.0.0.1:8080
```

For a direct network deployment, choose an address actually reachable from the client's environment. `127.0.0.1` always refers to the local network namespace of the process establishing the connection.

Do not confuse the following addresses:

| Example | Meaning |
| --- | --- |
| `http://127.0.0.1:8080/mcp` | Standalone MCP server available locally |
| `http://192.168.0.3:18088/mcp` | Example direct server on a private network |
| `http://192.168.0.3:18087/mcp` | Example ToolHive proxy for an MCP server |
| `https://ai.example.invalid/mcp-rest/tools/call` | LiteLLM gateway REST interface, not the native `mdocs` endpoint |

### 7.2. The HTTP server responds, but the client still does not work

The `streamable-http` transport is not an ordinary API returning a document for an arbitrary GET request. Calling an MCP tool requires the proper protocol communication sequence, including connection initialization and a tool invocation request. A single `curl` call without the appropriate headers and JSON-RPC data cannot establish whether the entire integration is working or broken.

Use the Python client or MCP Inspector from [Deployment](DEPLOYMENT.md#3-scenario-1--standalone-mcp-server) for testing.

If the direct server response reports a disallowed HTTP header:

| Message | What to check |
| --- | --- |
| `421 Invalid Host header` | Actual address used in the `Host` header, `http_allowed_hosts` parameter |
| `403 Invalid Origin header` | Client's `Origin` header, `http_allowed_origins` parameter |
| `400 Invalid Content-Type header` | Request format and MCP transport used |

The messages come from the HTTP transport protection mechanism in the MCP SDK. Other intermediary services may return the same status codes for different reasons.

For a client using the example address `http://192.168.0.3:18088/mcp`:

```toml
http_allowed_hosts = ["192.168.0.3:18088"]
```

If the client uses a DNS name or reverse proxy, inspect the actual `Host` header. `http_allowed_hosts` is not a list of authorized clients. Do not broaden these lists to arbitrary values merely to eliminate the error.

### 7.3. ToolHive diagnostics

If the direct server worked but the ToolHive-managed server does not, check:

```bash
thv list
thv logs mdocs
podman ps
ss -ltn | grep ':18087'
```

In the `--transport stdio` scenario, the application communicates with ToolHive through standard input and output; the ToolHive proxy exposes `streamable-http` to the client. The listening settings of `mdocs` itself do not set the proxy port in this scenario.

In the tested ToolHive version, the address displayed by `thv list` contained `127.0.0.1` even though the proxy listened on a specific network interface. Checking with `ss` and making an actual client connection established which address to use.

When testing through ToolHive, connect the test client without LiteLLM first. Test the gateway integration only after this succeeds.

### 7.4. Endpoint override is not approved by the administrator

Actual MCP tool message:

```text
Error executing tool search_docs: endpoint override is not approved by the administrator
```

The server deliberately rejected an unapproved `embedding_endpoint` or `rerank_endpoint` value. This does not mean the default endpoint is broken.

Omit these arguments (or set them to `null`) to use the configured services. If the administrator wants to expose an additional trusted endpoint, configure `allowed_embedding_urls` or `allowed_rerank_urls` as appropriate.

An allowed address does not guarantee model compatibility or the presence of vectors in the database. Because the API key is passed to the selected model endpoint, allow only trusted services. See [MCP access configuration](CONFIGURATION.md#7-mcp-server-access).

### 7.5. The AI model does not complete the task despite correct MCP responses

`mdocs` exposes four read-only tools. It is not an autonomous agent and does not decide which tools to call next.

If the model called `search_docs`, received results and then stopped without reading the documents, check:

- whether the client supports multiple tool calls within one user request;
- whether the model supports tool calls and all four operations are available;
- whether an intermediary gateway supplies tool results to the next model invocation;
- whether the client reached its own iteration, time or context limit;
- whether the prompt clearly requires retrieving contents and history and completing the task.

A `list_sources` request with an empty object `{}` is valid: the tool lists namespaces and does not require `query`. It is not another search request.

Example workflow for a task involving revision comparison:

```mermaid
flowchart LR
    A["search_docs"] --> B["document_history<br/>doc_id"]
    B --> C["get_document<br/>current revision"]
    B --> D["get_document<br/>previous revision"]
    C --> E["Comparison<br/>by client / model"]
    D --> E
```

The model may perform the operations above in a different order. If all responses from a simple MCP client are correct, but the AI client stops before completing the task, the problem does not necessarily originate in the `mdocs` server. Compare tool call traces across clients, not just the model's final text response.

## 8. Document retrieval and revision history

### 8.1. Document not found

Attempting to retrieve a nonexistent revision may return:

```text
Error executing tool get_document: document 9999999 not found
```

In this case, the MCP response contains `isError: true`. Check that `get_document` received the correct `doc_id` from the search result, not a `chunk_id` or `ordinal` number.

`doc_id` is a local identifier of a specific revision in the database. It may not match the identifier in another deployment, even if both contain the same document.

### 8.2. A response is incomplete or empty despite an existing document

An example response may contain:

```json
{
  "truncated": true,
  "next_offset": 4,
  "next_char_offset": 120
}
```

This is only an excerpt of an example response showing the continuation point. It means the client must resume reading **the same revision** with `offset = 4` and `char_offset = 120`.

```json
{
  "doc_id": 2,
  "offset": 4,
  "char_offset": 120,
  "max_chunks": 5
}
```

The `doc_id` shown is an example; use the identifier returned in your actual call. `offset` is the chunk ordinal, and `char_offset` is the character position in that chunk.

The program limits response size through `max_output_tokens`. Despite the name, in this version it is a serialized JSON size budget in UTF-8 bytes, not a count of LLM tokens. A client request cannot increase the limit above the value configured by the administrator.

```mermaid
flowchart LR
    A["get_document<br/>doc_id"] --> B{"truncated?"}
    B -->|false| C["Retrieval complete"]
    B -->|true| D["Read next_offset<br/>and next_char_offset"]
    D --> E["Resume with the same ID"]
    E --> B
```

If the budget is too small even for document metadata or the first chunk, the tool may return an error. In such a case, check the `max_output_tokens` configuration.

For `search_docs`, there is no equivalent cursor for resuming a clipped snippet; narrow the query or retrieve the relevant passage through `get_document`. For `list_sources` and `document_history`, continuation uses `next_offset`.

### 8.3. An inactive revision does not appear in search results

This is expected behavior. Regular search considers only records with `active = 1`.

```json
{
  "revisions": [
    {"id": 96, "revision": 2, "active": 1},
    {"id": 95, "revision": 1, "active": 0}
  ]
}
```

The above is an abbreviated example from the live documentation update test. The `document_history` tool also returns revision retrieval timestamps and continuation information. Searching for the old term will not return the inactive document, but `get_document` with its specific ID still allows it to be read.

Changing `version` is not a revision change. Revisions refer to the same combination of `source`, `uri` and `version`.

## 9. SQLite database

### 9.1. The server and CLI see different document counts

Check directory mounts and the `db_path` value. If the expected database is absent, initialization may create an empty database at a different path. Therefore, a successful `db stats` command returning zeros does not establish that existing data was lost.

For diagnostics, you can use the tools image and open the file in read-only mode:

```bash
podman run --rm -it --network none \
  --entrypoint sqlite3 \
  -v "$DATA_DIR:/data:ro,z" \
  "$MDOCS_TOOLS_IMAGE" \
  -readonly /data/mdocs.sqlite3
```

In the SQLite session:

```sql
.databases
.tables
SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name;
SELECT source, version, COUNT(*) AS documents
FROM documents
WHERE active = 1
GROUP BY source, version;
.quit
```

Commands starting with a dot (e.g. `.tables`) belong to the SQLite client and do not require a semicolon. SQL statements require a semicolon.

If a running WAL database cannot be read from a `:ro` mount because required auxiliary files are unavailable, inspect a consistent copy created using `db backup`.

### 9.2. The number of chunks and embeddings does not match the document count

During the tests, the database contained, among other things:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

This is not itself a sign of corruption.

- `active_documents` — number of active document revisions.
- `revisions` — number of all stored revisions.
- `chunks` — number of passages across all revisions.
- `embeddings` — number of vector records for all stored model keys.

Existing inactive revisions, their chunks and embeddings remain in the database. To determine vector completeness or the size of revision history, use the queries shown in [Database](DATABASE.md#7-example-diagnostic-queries).

### 9.3. Database is locked or a write error occurs

SQLite operates in WAL mode. The application uses `busy_timeout = 30000` ms. Concurrent reading and administrative documentation updates are intended, but several long-running writers may compete for the write lock.

Check whether:

- other indexing or administrative processes are running concurrently;
- the data directory and files belong to the correct user and have appropriate permissions;
- the filesystem has free space and properly supports SQLite locking mechanisms;
- no process is deleting or moving database files while the application is running.

Do not manually delete `mdocs.sqlite3-wal` or `mdocs.sqlite3-shm` to remove a lock. They may be required to read data correctly.

### 9.4. Backup, integrity checking and FTS5 rebuilding

Before repair operations, create a backup:

```bash
mdocs_local db backup /data/backup-before-repair.sqlite3
```

Choose a destination path that does not exist. The command refuses to overwrite an existing file and uses SQLite's backup mechanism.

A read-only integrity check can be performed more safely on the copy:

```bash
podman run --rm --network none \
  --entrypoint sqlite3 \
  -v "$DATA_DIR:/data:ro,z" \
  "$MDOCS_TOOLS_IMAGE" \
  -readonly /data/backup-before-repair.sqlite3 'PRAGMA integrity_check;'
```

Expected result:

```text
ok
```

If a problem with the full-text index has been identified and the underlying SQLite tables are consistent, consider:

```bash
mdocs_local db rebuild
```

The command rebuilds the FTS5 index from the chunks table. It does not repair arbitrary SQLite corruption, generate embeddings, remove old revisions or retrieve documents again.

Do not manually modify tables or the index to fix incomplete search results. In `mdocs 0.1.1`, there is no dedicated command for physically deleting an entire namespace or cleaning up revision history.

Backup, restore and index checking procedures: [Database](DATABASE.md#8-backup-and-recovery).

## 10. Preparing an issue report

If the problem persists, prepare a minimal, reproducible example:

- version from `mdocs --version`, operating system and container runtime;
- MCP transport used and whether a proxy sits between the client and server;
- indexing command or tool call arguments;
- sanitized output from `config show`, `db stats` and `sources`;
- expected result, actual response and exit status;
- log messages for the same test;
- if the problem depends on document contents, a small non-confidential document that reproduces it;
- for model services, model name, sanitized URL and API compatibility test result.

Do not include private certificates with keys, API keys, complete infrastructure screenshots, production databases or documents containing confidential information. A sanitized local test alone is often sufficient.

## Further information

- [Tutorial](TUTORIAL.md) — practical indexing examples.
- [CLI Reference](CLI-REFERENCE.md) — command parameters and exit codes.
- [Configuration](CONFIGURATION.md) — settings and their precedence.
- [MCP Reference](MCP-REFERENCE.md) — schemas, errors and response pagination.
- [Architecture](ARCHITECTURE.md) — search and extraction behavior.
- [Database](DATABASE.md) — SQLite administration and revisions.
- [Deployment](DEPLOYMENT.md) — standalone, Open WebUI and ToolHive with LiteLLM tests.

[Back to README](../README.md)
