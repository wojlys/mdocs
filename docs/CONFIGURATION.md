[Back to README](../README.md)

# Configuration — mdocs 0.1.0

A reference to the settings of `mdocs`, its TOML configuration file, environment variables, and how they interact. This document covers all configuration parameters available in version 0.1.0, their default values, permitted ranges, and configuration examples.

For first-time setup, see the [tutorial](TUTORIAL.md). For the syntax of all commands and options, see the [CLI reference](CLI-REFERENCE.md).

## Complete example configuration file

For general use, we recommend a TOML file: it keeps application settings and all source definitions in one place. Environment variables are particularly useful in automated deployments, isolated containers, and secret management systems. They can also be used without a TOML file. The exception to the recommendation to use TOML is real API keys — keep them outside the file, for example in an environment variable.

Do not set the same option in both TOML and the environment without a deliberate reason. Even an empty environment variable can override a valid value in the file, causing an error or unexpected behavior. The tables below provide details for each parameter. Before indexing, check the configuration using `mdocs config show` ([details](#2-configuration-precedence-and-value-formats)).

The test environment used LiteLLM as an AI gateway that centralizes access to models, provides consistent API interfaces, enables shared API key management, and exposes MCP servers through a single integration point. LiteLLM is not required by `mdocs`: the embedding and reranking service URLs can point directly to APIs compatible with the required protocols. Use your own URLs and model aliases in your environment. Specifying the URLs does not automatically enable either model service; `semantic` and `rerank` are independent switches. Enable them deliberately if the services are available and you want to use them.

The following `/data/config.toml` file includes all TOML keys available in `mdocs 0.1.0`, grouped by purpose. URLs using the `example.internal` domain are examples. Before indexing all sources, adapt the locations, mount the files, and ensure the services are accessible. Remove any source definitions you do not need. The `ca_bundle` key is commented out because TOML does not support a `null` value and a custom CA file is optional.

```toml
# Database and text processing
db_path = "/data/mdocs.sqlite3"
chunk_chars = 3600
max_download_bytes = 33554432
max_archive_bytes = 134217728
max_archive_members = 2000
timeout = 30.0

# Binary document extraction (Apache Tika)
tika_url = "http://tika.example.internal:9998/tika"

# Semantic retrieval and reranking
semantic = false
embedding_url = "https://models.example.internal/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"
embedding_batch = 16

rerank = false
rerank_url = "https://models.example.internal/rerank"
rerank_model = "Qwen3-Reranker-4b"
candidate_k = 40
max_output_tokens = 6000

# Authentication and TLS
# Leave the real secret in MDOCS_API_KEY, not in this file.
api_key = ""
# ca_bundle = "/certs/ca-bundle.crt"

# Server HTTP
http_host = "127.0.0.1"
http_port = 8080
http_allowed_hosts = []
http_allowed_origins = []

# Administrator-approved endpoint overrides for MCP clients
allowed_embedding_urls = []
allowed_rerank_urls = []

# Sources: all global keys must appear before the first [[sources]].

# Single HTTPS page (no following links)
[[sources]]
name = "python-pathlib"
location = "https://docs.python.org/3.13/library/pathlib.html"
kind = "web"
version = "3.13"
allowed_paths = ["/3.13/library/pathlib.html"]
max_depth = 0
max_pages = 1
crawl_delay = 0.1

# Sphinx inventory restricted to pathlib
[[sources]]
name = "python-symbols"
location = "https://docs.python.org/3.13/objects.inv"
kind = "sphinx"
version = "3.13"
allowed_paths = ["/3.13/objects.inv", "/3.13/library/pathlib.html"]
max_depth = 0
max_pages = 1
crawl_delay = 0.2

# Local text and Markdown documents
[[sources]]
name = "homelab"
location = "/docs"
kind = "local"
version = "1.0"
allowed_paths = []
max_depth = 2
max_pages = 100
crawl_delay = 0.1

# Local binary document extracted by Tika
[[sources]]
name = "office"
location = "/binary/sample.pdf"
kind = "local"
version = ""
allowed_paths = []
max_depth = 2
max_pages = 100
crawl_delay = 0.1

# Automatic recognition (here: local)
[[sources]]
name = "auto-test"
location = "/auto/example.txt"
kind = "auto"
version = "stable"
allowed_paths = []
max_depth = 2
max_pages = 100
crawl_delay = 0.1
```

The supported values of `kind` are `auto`, `local`, `web`, and `sphinx`. HTTPS is the protocol used in a source URL, and binary formats are recognized from the document itself — neither `https` nor `binary` is a valid `kind`. Therefore, the example contains two `local` definitions: one for text and Markdown files and another for PDF. Web scope parameters are also included in local definitions for completeness; they do not affect local file scanning.

After preparing the sources and checking the configuration, simply run:

```bash
mdocs config show
mdocs index
```

Running `mdocs index` without arguments processes all `[[sources]]` definitions in sequence and returns a separate JSON report for each. It does not generate embeddings automatically (use `mdocs index --embed` or run `mdocs embed` separately). Nor does it mean automatic periodic indexing or removal of missing files. In a container, you must also mount the appropriate directories and provide network connectivity; see the example in [section 4.2](#42-indexing-multiple-sources).

The behavior of `mdocs index` without arguments was tested against the version 0.1.0 code with five definitions: `web`, `sphinx`, local Markdown, local PDF, and `auto`. The test used local files and simulated HTTP/Tika services; the first execution added documents from all five sources, and the second reported them as unchanged. This was not a connectivity test against the example URLs in the TOML file above.

The following sections describe the groups of settings in this file. The 🟥 symbol indicates that a key has no corresponding CLI option. In the tables, "Empty variable" means a variable that exists but has the value `""`, rather than one that is unset.

## Table of contents
- [Complete example configuration file](#complete-example-configuration-file)

- [1. Configuration and database locations](#1-configuration-and-database-locations)
- [2. Configuration precedence and value formats](#2-configuration-precedence-and-value-formats)
- [3. Global parameters](#3-global-parameters)
- [4. Source definitions](#4-source-definitions)
- [5. Optional services, TLS, and API key](#5-optional-services-tls-and-api-key)
- [6. Search and parameter tuning](#6-search-and-parameter-tuning)
- [7. MCP server access](#7-mcp-server-access)
- [8. Example configurations](#8-example-configurations)
- [9. Applying changes and diagnostics](#9-applying-changes-and-diagnostics)

## 1. Configuration and database locations

### 1.1. Default paths

| Resource | In the project container | Outside the container, without explicit settings |
| --- | --- | --- |
| TOML file | `/data/config.toml` | `$XDG_CONFIG_HOME/mdocs/config.toml` or `$HOME/.config/mdocs/config.toml` |
| SQLite database | `/data/mdocs.sqlite3` | `$XDG_DATA_HOME/mdocs/mdocs.sqlite3` or `$HOME/.local/share/mdocs/mdocs.sqlite3` |

XDG variables apply if they are set and no other location has been selected. The supplied `Containerfile` sets `MDOCS_CONFIG=/data/config.toml` and `MDOCS_DB_PATH=/data/mdocs.sqlite3`, so the default XDG paths are not used inside the standard image.

| Environment variable | Type | Meaning |
| --- | --- | --- |
| `MDOCS_CONFIG` | `string` (path) | Full path to the selected TOML file. An empty value means `.`, not the default path; reading the file may fail. |
| `MDOCS_DB_PATH` | `string` (path) | Full path to the SQLite database in use. |
| `XDG_CONFIG_HOME` | `string` (path) | Base configuration directory when neither `MDOCS_CONFIG` nor `--config` is specified. |
| `XDG_DATA_HOME` | `string` (path) | Base data directory when `db_path` is not specified in TOML or through `MDOCS_DB_PATH`. |

`MDOCS_CONFIG`, `XDG_CONFIG_HOME`, and `XDG_DATA_HOME` are variables used to determine paths, not global TOML keys. `MDOCS_DB_PATH` has the corresponding TOML key `db_path`.

The global option `--config PATH` selects a different TOML file regardless of `MDOCS_CONFIG`. Specify it before the command name:

```bash
mdocs --config /data/alternative.toml config show
```

Selecting a different TOML file does not automatically switch databases. To use a different database in a container, explicitly change `MDOCS_DB_PATH`:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  localhost/mdocs:0.1.0 db stats
```

### 1.2. Initialization

For the examples below, we use the persistent data directory prepared in the [tutorial](TUTORIAL.md#13-test-directories).

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 config init

podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 db init
```

`config init` creates an example configuration and never overwrites an existing file. It contains default service URLs from the original development environment and a commented-out source definition. These are not required external project services — if you use optional services, adapt their URLs and model names to your environment.

`db init` initializes the SQLite database. If the TOML file does not exist, `mdocs` can operate using defaults and environment variables; creating a TOML file with `config init` is not a prerequisite for running the program. As a result, an incorrect configuration file location may go unnoticed.

### 1.3. Configuration inside a container

Paths in TOML or passed to `mdocs` refer to the filesystem visible to the application process. Do not use a host path as a parameter if that directory is mounted at a different location inside the container.

```mermaid
flowchart LR
    subgraph H["Host"]
        D["$HOME/mdocs-test/data"]
        DOC["$HOME/mdocs-test/docs"]
        CERT["$HOME/certs"]
    end
    subgraph C["Container"]
        A["/data<br/>TOML + SQLite"]
        B["/docs<br/>Documentation"]
        E["/certs<br/>CA certificates"]
    end
    D -->|rw| A
    DOC -->|ro| B
    CERT -->|ro| E
```

- The data directory containing the SQLite database must remain writable while the server is running. The container runs as UID/GID `10001`, with rootless Podman ID mapping.
- Mount source directories and the certificate directory read-only unless `mdocs` needs to modify them.
- The examples use the shared SELinux label `:z` because both administrative containers and the server may access the database concurrently. If SELinux is not active on the host, omit `:z` and retain `:ro` for read-only mounts.
- In the standard image, the working directory is `/data`. Relative paths are not automatically resolved against the directory containing the selected TOML file. Prefer absolute paths for container deployments.
- Do not assume that `$HOME` inside a TOML value will be expanded by the shell. TOML is not a shell script.

## 2. Configuration precedence and value formats

### 2.1. Order of precedence

For parameters that can be overridden in several ways, the following order applies, from highest to lowest priority:

```mermaid
flowchart LR
    A["CLI command option"] -->|Absent| B["Environment variable<br/>MDOCS_*"]
    B -->|Absent| C["TOML value"]
    C -->|Absent| D["Default value"]
```

Not all settings have a corresponding CLI option. For such settings, the environment variable takes precedence, followed by TOML. The program skips a TOML key based on the presence of the corresponding environment variable, even if it is empty. Therefore, an empty string may apply to text fields; for numbers, booleans, and lists, an empty variable may cause startup to fail.

When provided, `--config` selects the file rather than overriding individual settings in that file. In particular, the default `MDOCS_DB_PATH` variable supplied by the container image still takes precedence over `db_path` in TOML.

Example: selecting the HTTP port:

| Layer | Example value |
| --- | --- |
| Program default | `8080` |
| TOML: `http_port = 8081` | `8081` |
| Environment: `MDOCS_HTTP_PORT=8082` | `8082` |
| CLI: `serve --port 8083` | **`8083`** |

If `--port` were omitted, the value would be `8082`. A separate invocation of `config show` would display `8082`, not `8083`, because the CLI option applies only to the server invocation in which it was provided. CLI options do not overwrite the TOML file.

### 2.2. Parameters overridden through the CLI

| `/data/config.toml` | CLI option | Commands |
| --- | --- | --- |
| `tika_url` | `--extract-endpoint URL` | `index` |
| `embedding_url` | `--embedding-endpoint URL` | `index`, `search`, `embed` |
| `rerank_url` | `--rerank-endpoint URL` | `search` |
| `http_host` | `--host HOST` | `serve` |
| `http_port` | `--port N` | `serve` |
| `max_output_tokens` | `--max-output-tokens N` | `search`, `get`; per-invocation limit |

For `max_output_tokens`, the CLI option can only reduce the effective budget to a value that does not exceed the global limit. It cannot increase it beyond the configured value.

`--source`, `--version`, `--kind`, `--allowed-path`, `--max-pages`, and `--max-depth` have different semantics for explicit locations and sources defined in TOML. See [section 4](#4-source-definitions) for details.

### 2.3. Value types

| Type | TOML example | Example Bash assignment |
| --- | --- | --- |
| `string` | `embedding_model = "Qwen3-Embedding-0.6b"` | `export MDOCS_EMBEDDING_MODEL="Qwen3-Embedding-0.6b"` |
| `bool` | `semantic = true` | `export MDOCS_SEMANTIC=true` |
| `int` | `chunk_chars = 3600` | `export MDOCS_CHUNK_CHARS=3600` |
| `float` | `timeout = 30.0` | `export MDOCS_TIMEOUT=30.0` |
| `array[string]` | `http_allowed_hosts = ["mdocs.example.internal:18087"]` | `export MDOCS_HTTP_ALLOWED_HOSTS='["mdocs.example.internal:18087"]'` |
| `array[object]` | Array of tables `[[sources]]` | `export MDOCS_SOURCES='[{"name":"local","location":"/docs"}]'` |

The types in the tables describe values as interpreted by `mdocs`; all environment variables are actually passed to the process as text.

Use `true` and `false` for booleans and ordinary numeric notation for numbers. In TOML, decimals use a period, not a comma. For lists and objects passed through environment variables, use valid JSON — a comma-separated list of names without brackets is not a valid array representation.

Paths, URLs, and model names are text values (`string`). The `ca_bundle` field may be unset, in which case `config show` displays `null`. TOML has no `null` value; to use the default CA settings, omit the `ca_bundle` key and do not pass its corresponding environment variable.

### 2.4. Passing environment variables to a container

```bash
export MDOCS_CHUNK_CHARS=4096
export MDOCS_SEMANTIC=false

podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_CHUNK_CHARS \
  -e MDOCS_SEMANTIC \
  localhost/mdocs:0.1.0 config show
```

Values exported in the host shell are not automatically passed to the container. Podman's `-e NAME` option passes the value of that variable from the shell, whereas `-e NAME=VALUE` sets the value directly for that container. Use uppercase `MDOCS_*` names — the mechanism that skips TOML values checks the exact uppercase variable names.

You can also prepare an environment file:

```dotenv
MDOCS_SEMANTIC=false
MDOCS_RERANK=false
MDOCS_CHUNK_CHARS=4096
MDOCS_MAX_OUTPUT_TOKENS=6000
```

and pass it using Podman's `--env-file /path/to/mdocs.env` option. `mdocs 0.1.0` does not automatically load a `.env` file from the working directory.

**Note on empty values:**

- `MDOCS_API_KEY=""` is an explicit empty value — it can override a valid key from TOML. This occurred during testing with MCP Inspector.
- An empty numeric or boolean variable, or a list represented as an empty string, is not equivalent to an unset variable. It can cause a parameter validation error.
- `MDOCS_CA_BUNDLE=""` does not disable custom CA configuration. In testing, it was interpreted as the path `.`; attempting to use that path as a CA file is invalid. Remove the variable and any `ca_bundle` setting in TOML to return to default TLS verification.
- `MDOCS_SOURCES=""` causes a configuration loading error (`SettingsError`); it is not an empty list.
- `MDOCS_SOURCES='[]'` represents an explicit empty source list, replacing the list from TOML.

Running `unset NAME` in the host terminal removes the variable from the current shell, but does not change the configuration of existing containers and processes. With no environment override, `mdocs` falls back to the TOML value or the default. Variables defined in the container image itself still apply unless overridden.

### 2.5. Parameter validation during startup

Global settings are validated when the configuration is loaded (including by `config show`). Unknown global TOML keys produce the error `Extra inputs are not permitted`. The numeric ranges listed below are enforced by the program. Invalid JSON passed in a list environment variable causes a settings loading error.

Unknown fields inside an individual source definition may be ignored without error in `mdocs 0.1.0`. Therefore, check the output of `config show` after changing `[[sources]]` as well. Validating an endpoint URL as a `string` does not confirm its availability or compatibility with the required protocol.

## 3. Global parameters

The tables list keys from the example TOML file, their corresponding environment variables, and the program defaults (not necessarily the values in the example). All global values apply to a single `mdocs` process configuration unless an override is supplied for a specific CLI command or MCP tool call.

### 3.1. Database, chunking, and input limits

| TOML key | Environment variable | Type | Default | Range / meaning | Empty environment variable / CLI |
| --- | --- | --- | --- | --- | --- |
| `db_path` | `MDOCS_DB_PATH` | `string` (path) | XDG path; `/data/mdocs.sqlite3` in the image | Path to the SQLite database file. | Becomes `.` (a directory rather than a database file). 🟥 No CLI option. |
| `chunk_chars` | `MDOCS_CHUNK_CHARS` | `int` | `3600` | `256–24000`; maximum chunk text length in characters. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `max_download_bytes` | `MDOCS_MAX_DOWNLOAD_BYTES` | `int` | `33554432` (32 MiB) | `1024–268435456` (256 MiB); size limit for an individual read or download. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `max_archive_bytes` | `MDOCS_MAX_ARCHIVE_BYTES` | `int` | `134217728` (128 MiB) | At least `1024`; no upper limit enforced by the program. Total size limit for extracted archive contents. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `max_archive_members` | `MDOCS_MAX_ARCHIVE_MEMBERS` | `int` | `2000` | `1–100000`; maximum number of archive members. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `timeout` | `MDOCS_TIMEOUT` | `float` | `30.0` | Greater than `0`, maximum `300`; HTTP client operation `timeout` in seconds. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |

#### chunk_chars

Default: `3600` characters. Permitted range: `256–24000`.

This parameter specifies the maximum text length of a single chunk created during indexing. It does not mean that each chunk must contain that exact number of characters. The length includes text characters, including spaces and line breaks, but not metadata stored alongside the text (e.g. the document title and heading path). It is not a byte limit or a model token limit.

Example Markdown document `network.md`:

```markdown
# Network
Router address: 192.0.2.1.

## DNS
Name server: 192.0.2.53.

# Backups
Perform backups daily.
```

With `chunk_chars = 256`, the algorithm first creates three sections based on the headings. Each fits within the limit, resulting in three chunks. The `ordinal` field is the sequential chunk number within a given document revision, starting at `0`.

| `ordinal` | `heading` | Contents of `text` (`\n` represents a new line) |
| ---: | --- | --- |
| `0` | `Network` | `# Network\nRouter address: 192.0.2.1.` |
| `1` | `Network / DNS` | `## DNS\nName server: 192.0.2.53.` |
| `2` | `Backups` | `# Backups\nPerform backups daily.` |

The result was verified against the actual version 0.1.0 algorithm. For longer documents, the program does not mechanically split the text at fixed character intervals:

1. In Markdown, it first splits the document at ATX headings (`#`, `##`, …, `######`) outside recognized code blocks. Each section has its own heading path.
2. If a section exceeds the limit, the program prefers a line break in the second half of the permitted length, followed by a space.
3. If no suitable split point is found, the program cuts the text exactly at the limit, even in the middle of a word or code line. It removes unnecessary whitespace from the edges of fragments. It does not intentionally create overlapping chunks.

| Setting | Possible effect |
| --- | --- |
| Smaller value | More small chunks and potentially more precise matches. Related information may become separated; more records and embeddings must be created. |
| Larger value | Fewer chunks and more context in each fragment. Risk of combining several topics, less precise matches, and larger inputs for embedding and reranking models. |

When choosing a value, also consider model context limits: `mdocs` limits the number of characters, but model services may limit the number of tokens. The title and heading path added by `mdocs` to the embedding input also consume context.

Changing `chunk_chars` for an existing database requires reindexing all documents whose chunking you want to adjust to the new value. If the change is intended to cover the entire database, reprocess all sources, including those indexed outside TOML. If the resulting chunking changes, the program creates a new active document revision (the previous revision and its chunks remain in the database, but the document is marked `active = 0`; chunks themselves have no separate `active` field). If both chunking and content remain identical, no new revision is created. If you use semantic search, generate missing embeddings for the new active chunks with `mdocs embed`.

Version `0.1.0` does not offer configurable chunk overlap, a minimum chunk size, or a maximum Markdown heading level.

🟥 No CLI option for `chunk_chars`. An empty `MDOCS_CHUNK_CHARS` causes a parameter validation error.

#### Input limits

| Limit | What is checked |
| --- | --- |
| `max_download_bytes` | Each local file, downloaded file or HTTP page, archive file itself, individual extracted archive member, Tika response, and embedding or reranking service response. |
| `max_archive_bytes` | Total declared size of archive members after decompression. This limit also restricts the size of decompressed Sphinx Inventory data. |
| `max_archive_members` | The number of ZIP or TAR entries, including directories and entries whose formats are not indexed. |

```mermaid
flowchart LR
    A["ZIP / TAR file"] --> B["max_download_bytes<br/>file size"]
    B --> C["max_archive_bytes<br/>max_archive_members<br/>total size and entry count"]
    C --> D["max_download_bytes<br/>individual entry size"]
    D --> E["Extraction<br/>and indexing"]
```

The diagram shows three checks performed by `mdocs`: first, `max_download_bytes` limits the ZIP/TAR file itself. During extraction, `max_archive_bytes` limits the total declared size of entries, while `max_archive_members` limits their number. For each individual entry, `max_download_bytes` applies again, both when checking the declared size and when reading its contents. Entry checks are performed during extraction, not in three separate passes over the entire archive.

Increasing `max_archive_bytes` does not change the other limits. None of these limits restricts database size or total memory consumption. Exceeding a limit causes processing of the archive to fail, but documents already saved may remain in the database.

Size values are specified in **bytes**. 1 MiB = 1048576 bytes. Example of increasing the limits when necessary for a trusted collection of documents:

```toml
max_download_bytes = 67108864
max_archive_bytes = 268435456
max_archive_members = 4000
```

Consider the impact of raised limits on memory usage and processing time. The absence of a program-enforced upper bound for `max_archive_bytes` does not mean that arbitrary archive sizes can be processed safely on a particular machine.

🟥 No CLI options for `max_download_bytes`, `max_archive_bytes`, or `max_archive_members`.

#### timeout

The `timeout` parameter specifies how long `mdocs` waits for individual HTTP operations (e.g. connecting or reading data) when retrieving documentation using `--kind web` or `--kind sphinx`. It also applies when communicating with Tika, the embedding service, and the reranker. It is not a time limit for the entire indexing operation or a session duration limit imposed by a remote HTTP/HTTPS server.

🟥 No CLI option for `timeout`. An empty `MDOCS_TIMEOUT` causes a parameter validation error.

### 3.2. Service endpoints and authentication

| TOML key | Environment variable | Type | Default | Meaning | Empty environment variable / CLI |
| --- | --- | --- | --- | --- | --- |
| `tika_url` | `MDOCS_TIKA_URL` | `string` | Development environment URL¹ | Full URL for Apache Tika-compatible extraction via `HTTP PUT`. | Empty URL; binary extraction will fail. |
| `embedding_url` | `MDOCS_EMBEDDING_URL` | `string` | Development environment URL¹ | Full URL of an OpenAI Embeddings API-compatible endpoint. | Empty URL; service requests will fail. |
| `embedding_model` | `MDOCS_EMBEDDING_MODEL` | `string` | `qwen3-embedding-0.6b` | Embedding model name or alias. | Empty model name; the service may reject the request. 🟥 No CLI option. |
| `rerank_url` | `MDOCS_RERANK_URL` | `string` | Development environment URL¹ | Full URL for Cohere API-compatible reranking. | Empty URL; service requests will fail. |
| `rerank_model` | `MDOCS_RERANK_MODEL` | `string` | `qwen3-reranker-4b` | Reranking model name or alias. | Empty model name; the service may reject the request. 🟥 No CLI option. |
| `api_key` | `MDOCS_API_KEY` | `string` (secret) | **Empty string** | Shared `Bearer` key for model services. | Replaces the TOML value with an empty string; no authorization header. 🟥 No CLI option. |
| `ca_bundle` | `MDOCS_CA_BUNDLE` | `string` (path) / unset | Unset (`null` in `config show`) | Path to a PEM file containing trusted CA certificates. | Becomes `.`; invalid CA file. 🟥 No CLI option. |

¹ The source code and configuration template of version `0.1.0` contain URLs from the original development environment. They are omitted here for privacy. Before enabling optional services, set your own URLs in TOML or environment variables. The model names in the table reflect the defaults of this version. Do not treat them as publicly accessible services supplied with the project. `mdocs` does not download models itself and does not require these services for basic `keyword` searches. See [section 5](#5-optional-services-tls-and-api-key).

### 3.3. Search and embeddings

| TOML key | Environment variable | Type | Default | Range / meaning | Empty environment variable / CLI |
| --- | --- | --- | --- | --- | --- |
| `semantic` | `MDOCS_SEMANTIC` | `bool` | `false` | Enables semantic search in `auto` mode. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `rerank` | `MDOCS_RERANK` | `bool` | `false` | Enables reranking in `auto` and `hybrid` modes when candidates exist. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `candidate_k` | `MDOCS_CANDIDATE_K` | `int` | `40` | `5–200`; base candidate limit for BM25, vector search, and the ranked list passed to the reranker ([details](#63-candidate_k-and-result-limit)). | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `embedding_batch` | `MDOCS_EMBEDDING_BATCH` | `int` | `16` | `1–128`; number of texts sent in a single embedding generation batch. | Parameter validation error (`ValidationError`). 🟥 No CLI option. |
| `max_output_tokens` | `MDOCS_MAX_OUTPUT_TOKENS` | `int` | `6000` | `512–30000`; internal response data size limit in UTF-8 bytes, not model tokens ([details](#64-max_output_tokens)). | Parameter validation error (`ValidationError`). |

These parameters do not configure the language model itself. `mdocs` does not set its context window, temperature, or maximum generated text length. See [section 6](#6-search-and-parameter-tuning).

### 3.4. Source list

| TOML key | Environment variable | Type | Default | Meaning | Empty environment variable / CLI |
| --- | --- | --- | --- | --- | --- |
| `sources` | `MDOCS_SOURCES` | `array[object]` | `[]` | Source definitions for repeated indexing. Written as `[[sources]]` in TOML. | List loading error (`SettingsError`). 🟥 No CLI option. |

See [section 4](#4-source-definitions) for a description of all fields within an individual source.

### 3.5. HTTP server and approved endpoints

| TOML key | Environment variable | Type | Default | Range / meaning | Empty environment variable / CLI |
| --- | --- | --- | --- | --- | --- |
| `http_host` | `MDOCS_HTTP_HOST` | `string` | `127.0.0.1` | HTTP server listening address. | Empty address; does not revert to the default. Do not set an empty address. |
| `http_port` | `MDOCS_HTTP_PORT` | `int` | `8080` | `1–65535`; HTTP server listening port. | Parameter validation error (`ValidationError`). |
| `http_allowed_hosts` | `MDOCS_HTTP_ALLOWED_HOSTS` | `array[string]` | `[]` | Allows additional addresses or hostnames through which clients connect to the HTTP server ([details](#72-allowed-host-and-origin)). | List loading error (`SettingsError`). 🟥 No CLI option. |
| `http_allowed_origins` | `MDOCS_HTTP_ALLOWED_ORIGINS` | `array[string]` | `[]` | Allows additional web application origins from which a browser connects ([details](#72-allowed-host-and-origin)). | List loading error (`SettingsError`). 🟥 No CLI option. |
| `allowed_embedding_urls` | `MDOCS_ALLOWED_EMBEDDING_URLS` | `array[string]` | `[]` | Allows an MCP client to specify a different approved embedding server ([details](#73-approving-additional-model-endpoints)). | List loading error (`SettingsError`). 🟥 No CLI option. |
| `allowed_rerank_urls` | `MDOCS_ALLOWED_RERANK_URLS` | `array[string]` | `[]` | Allows an MCP client to specify a different approved reranking server ([details](#73-approving-additional-model-endpoints)). | List loading error (`SettingsError`). 🟥 No CLI option. |

## 4. Source definitions

### 4.1. Fields of an individual source

A TOML file can contain any number of `[[sources]]` definitions, allowing documentation to be reindexed without supplying all parameters on the command line.

| Field in `[[sources]]` | Type | Default | Range / meaning |
| --- | --- | --- | --- |
| `name` | `string` | Required | `1–128` characters; namespace name (`source`). |
| `location` | `string` | Required | Path to a file or directory, or an HTTP(S) URL. |
| `kind` | `string` | `auto` | `auto`, `local`, `web`, `sphinx`. |
| `version` | `string` | **Empty string** | `0–128` characters; an arbitrary text label for the documentation. |
| `allowed_paths` | `array[string]` | `[]` | Allowed URL paths in `web` and `sphinx` modes; an empty list means the default scope derived from the source URL. |
| `max_depth` | `int` | `2` | `0–20`; maximum depth for following HTML links. |
| `max_pages` | `int` | `100` | `1–10000`; limit on visited page URLs. |
| `crawl_delay` | `float` | `0.1` | `0–60` s; delay before subsequent page downloads. |

The `location` field corresponds to the positional argument of the `index` command, not a `--location` option. The other equivalents for an explicit location are `name` → `--source`, `kind` → `--kind`, `version` → `--version`, `allowed_paths` → `--allowed-path`, `max_depth` → `--max-depth`, and `max_pages` → `--max-pages`. 🟥 No CLI option for `location` (it is a positional argument) or `crawl_delay` (configurable in a source definition).

Fields belonging to individual source definitions do not have separate global environment variables such as `MDOCS_KIND`, `MDOCS_VERSION`, or `MDOCS_MAX_PAGES`. Set them within a specific `[[sources]]` table or replace the entire list through `MDOCS_SOURCES`. Some fields can also be supplied through the CLI when indexing an explicit location.

`name` is a logical namespace, while `version` is an additional text filter, e.g. `3.13`, `stable`, or `snapshot-2026-01`. They are not database isolation or access control mechanisms. The program does not interpret `version` as a number or automatically select the latest version. A document's identity is determined by the combination of `source`, `uri`, and `version`.

### 4.2. Indexing multiple sources

Use the definitions from the [complete example configuration file](#complete-example-configuration-file). All global TOML keys must appear before the first `[[sources]]` table. A key placed after its header becomes a field of that table rather than a global setting and may be ignored.

To process only the definition named `homelab`:

```bash
mdocs index --source homelab
```

To process all five definitions using the configuration file on the host and the container image:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/mdocs-test/docs:/docs:ro,z" \
  -v "$HOME/mdocs-test/binary:/binary:ro,z" \
  -v "$HOME/mdocs-test/auto:/auto:ro,z" \
  localhost/mdocs:0.1.0 index
```

This requires the example directories and files, a running Tika service, and connectivity to the web services; mount a custom CA bundle if necessary. If you configure a real API key, pass it only to processes that need it. Without `--embed`, indexing does not use embedding models or the reranker.

The program reads all definitions in file order and attempts to index each one. If no definition matches or the list is empty, the command fails. If processing reports errors for individual sources, the program returns exit code `4` after completing the loop. This is not automatic scheduled synchronization or document removal; it is a one-time administrative operation.

### 4.3. Remote source type and scope

| `kind` | Behavior |
| --- | --- |
| `auto` | Recognizes an HTTP(S) location as `web`; otherwise selects `local`. Does not automatically detect Sphinx Inventory. |
| `local` | Reads the specified file or scans a directory. |
| `web` | Retrieves the initial URL and may visit additional URLs within the permitted scope. |
| `sphinx` | Reads Sphinx Inventory v2, then retrieves pages and symbol information from the inventory. |

A **path prefix** is the initial part of a URL path that defines the scope within which the program can retrieve documentation. It is not a separate configuration parameter in a `[[sources]]` section. When `allowed_paths` is empty, `mdocs` derives the prefix automatically from the initial URL in `location`:

- If the URL path ends with `/`, the entire path is retained.
- Otherwise, the program removes the last path segment, leaving the parent directory path (equivalent to a `dirname` operation on the URL path, retaining the trailing slash). It does not check the file extension or search for a common prefix among discovered links.

| `location` | Automatic prefix |
| --- | --- |
| `https://docs.python.org/3.13/library/pathlib.html` | `/3.13/library/` |
| `https://docs.python.org/3.13/objects.inv` | `/3.13/` |
| `https://docs.example.internal/manual/` | `/manual/` |
| `https://docs.example.internal/manual` | `/` |

The trailing slash therefore matters even in URLs without a file extension. A non-empty `allowed_paths` list replaces the automatic prefix. Matching accepts an exact path or a prefix at a path segment boundary and does not allow leaving the same scheme, host, and port. The check also applies to redirects. In `sphinx` mode, the permitted scope must include the inventory file being downloaded.

This mechanism applies to remote sources (`web`, `sphinx`, and `auto` recognized as `web`). For local sources, the program does not calculate such a prefix.

Examples with an empty list `allowed_paths = []` (other fields as in the main example file):

```toml
# web: default prefix /3.13/library/
[[sources]]
name = "python-web"
kind = "web"
location = "https://docs.python.org/3.13/library/pathlib.html"
allowed_paths = []

# sphinx: default prefix /3.13/
[[sources]]
name = "python-sphinx"
kind = "sphinx"
location = "https://docs.python.org/3.13/objects.inv"
allowed_paths = []

# local: allowed_paths has no effect
[[sources]]
name = "homelab"
kind = "local"
location = "/docs"
allowed_paths = []

# auto + URL: same as web; prefix /manual/
[[sources]]
name = "auto-web"
kind = "auto"
location = "https://docs.example.internal/manual/"
allowed_paths = []

# auto + file: same as local
[[sources]]
name = "auto-local"
kind = "auto"
location = "/auto/example.txt"
allowed_paths = []
```

- `web`: links to other pages under `/3.13/library/` may be visited, but not links to `/3.13/tutorial/` or another domain. With `max_depth = 0`, only the initial page is downloaded.
- `sphinx`: the program retrieves the inventory from `/3.13/objects.inv`, then considers symbol URLs within that directory and its subdirectories, subject to `max_pages` and `max_depth`. An empty list can therefore broaden the scope considerably beyond the `pathlib` module.
- `local`: the `allowed_paths` list is ignored. If `location` points to a directory (e.g. `/docs`), the program scans supported files in that directory and its subdirectories. If it points to a file (e.g. `/docs/example.md`), only that file is indexed, not its entire parent directory. This also applies to a local PDF passed to Tika.
- `auto`: a URL starting with `http://` or `https://` behaves like `web`, while a filesystem location behaves like `local`. It does not automatically recognize an inventory as `sphinx`.

Sphinx can create separate documents for symbols pointing to different anchors on the same page. Therefore, `max_pages=1` does not mean a maximum of one document record; it limits the number of visited page URLs, excluding the separate inventory download. `max_depth=0` prevents following additional HTML links but does not prevent fetching pages referenced by the inventory.

The `crawl_delay` value applies to subsequent page downloads, not the processing time of an individual document, the Tika request limit, or delays between embedding batches. For an explicit location supplied directly through the CLI, the default value of `0.1` s is used; version 0.1.0 has no `--crawl-delay` option.

### 4.4. Replacing source definitions through the environment

`MDOCS_SOURCES` replaces the entire `[[sources]]` list, not an individual definition.

- `MDOCS_SOURCES=""` — an existing but empty variable causes the TOML list to be skipped and produces a settings loading error (`SettingsError`).
- `MDOCS_SOURCES='[]'` — valid JSON, but an empty list of definitions; running `mdocs index` without an explicit location fails because no source is configured. It does not remove documents from the database.
- Unset variable — the TOML list remains available.

Check the environment before running the program, particularly when combining environment variables and TOML during testing. `mdocs config show` displays the effective settings, whereas `mdocs sources` lists sources of already indexed active documents.

🟥 No CLI option for replacing the entire `sources` list.

### 4.5. Indexing an explicit location versus a configured source

```bash
# Explicit location and CLI parameters.
mdocs index /docs --source homelab --version 1.0

# Location and fields from the homelab definition in TOML.
mdocs index --source homelab
```

In the second case, the `--kind`, `--version`, `--allowed-path`, `--max-pages`, and `--max-depth` options do not override the configured source fields in `mdocs 0.1.0`. To change those fields, edit the specific definition or pass an explicit location with the appropriate options.

The `--sync` and `--embed` options remain one-time CLI options for the entire invocation. They are not defined as source fields in TOML. The administrator decides when to synchronize documentation and when to generate missing embeddings.

> Before using `--sync`, ensure that the source is complete and dedicated to its `source` and `version` combination. If several definitions share the same namespace and `version`, synchronizing each one separately may deactivate documents belonging to the other. `--sync` operates on the entire `source` and `version` combination, not only the specified directory. See the [CLI reference](CLI-REFERENCE.md#26-synchronization).

## 5. Optional services, TLS, and API key

### 5.1. Apache Tika

Apache Tika is an optional service for extracting content from binary documents, including PDF, DOCX, XLSX, and PPTX. `mdocs` sends the document contents via `HTTP PUT` and expects a text response. No LLM or embedding model is needed for extraction itself.

Example configuration:

```toml
tika_url = "http://tika.example.internal:9998/tika"
```

or:

```bash
export MDOCS_TIKA_URL="http://tika.example.internal:9998/tika"
```

Specify the full extraction endpoint URL, not just the host address; `mdocs` does not automatically append `/tika`. Adapt the port and hostname to your instance. At the application level, `mdocs 0.1.0` has no authentication or API key setting for Tika. The `MDOCS_API_KEY` key is used only for outgoing requests to model services.

Indexing binary files requires connectivity to Tika. Once the extracted text is saved, ordinary `keyword` searches and document retrieval no longer require this service. For local Tika setup instructions and file format tests, see the [tutorial](TUTORIAL.md#7-pdf-and-office-via-apache-tika).

### 5.2. Model endpoints

`mdocs` supports the required HTTP protocols rather than a particular service provider. LiteLLM can act as a gateway to your own models, but it is not required if the appropriate endpoints are accessible directly.

| Service | Interface | Example path | Models used in tests |
| --- | --- | --- | --- |
| Embedding | OpenAI-compatible Embeddings API | `/v1/embeddings` | `Qwen3-Embedding-0.6b` (`1024` dimensions) |
| Rerank | Cohere-compatible reranking | `/rerank` | `Qwen3-Reranker-4b` |

```toml
embedding_url = "https://models.example.internal/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"

rerank_url = "https://models.example.internal/rerank"
rerank_model = "Qwen3-Reranker-4b"
```

These URLs are examples. Provide `mdocs` with the full URL supporting the relevant request type. Do not supply only the API base URL or the chat completions endpoint. Model names must match the actual aliases available on the selected endpoint, including case. The program does not automatically negotiate a model or select one based on the gateway's model list.

Specifying URLs and model names does not automatically enable semantic search, reranking, or vector generation. These are controlled by the `semantic` and `rerank` settings and by the `embed` command or `index --embed` option.

🟥 No CLI options for `embedding_model` or `rerank_model`.

### 5.3. API key

`MDOCS_API_KEY` is a single shared key for requests to the embedding and reranking endpoints. If non-empty, `mdocs` passes it in the HTTP `Authorization` header as a `Bearer` token. Version 0.1.0 has no separate keys for the two endpoints. Send documents and the key only to trusted services.

Instead of storing the key in `config.toml` or in a command, read it into the active Bash session:

```bash
read -rsp 'Model services API key: ' MDOCS_API_KEY
printf '\n'
export MDOCS_API_KEY
```

`read -rsp` does not display the characters entered or record them in shell command history; only the `read` command itself remains in the history. Then pass the key to the container using `-e MDOCS_API_KEY` or an appropriate secret management mechanism. Do not enter the actual key directly into command arguments. Do not use `set -x` during this procedure.

> The key may still be accessible to administrators or processes with access to the environment of the running container. Masking by `config show` is not encryption or a means of protecting access to process environments. Do not commit keys to the repository or display them in screenshots.

🟥 No CLI option for `api_key`.

### 5.4. Custom certificate authority (CA)

By default, `mdocs` uses the HTTP client's TLS verification mechanism. If your HTTPS endpoint uses a custom trusted CA, you can specify a file containing CA certificates in PEM format.

#### Creating a custom CA bundle on Fedora 45

Fedora identifies the actual trusted PEM certificate bundle file as `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem`. Older paths under `/etc/pki/tls/certs/` or `/etc/ssl/` may be symbolic links or may be absent following distribution changes. Sources: [Fedora Project change](https://fedoraproject.org/wiki/Changes/droppingOfCertPemFile), [ca-certificates package test](https://fedoraproject.org/wiki/QA:Testcase_ca_certificate), [Fedora 45 package file list](https://packages.fedoraproject.org/pkgs/ca-certificates/ca-certificates/fedora-45-updates.html).

First confirm the location on your Fedora 45 host, then create a copy of the file for `mdocs`. We assume that `myCA.crt` is the verified public certificate of your CA in PEM format, not a private key.

```bash
sudo dnf install ca-certificates
system_bundle=/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem
test -f "$system_bundle" && test ! -L "$system_bundle" || { echo "Invalid CA bundle path" >&2; exit 1; }
stat -c '%F %n' "$system_bundle"
openssl x509 -in myCA.crt -noout -subject -issuer -fingerprint -sha256 || exit 1

mkdir -p "$HOME/certs"
cp "$system_bundle" "$HOME/certs/ca-bundle.crt"
printf '\n' >> "$HOME/certs/ca-bundle.crt"
cat myCA.crt >> "$HOME/certs/ca-bundle.crt"
```

The resulting bundle contains both the system certificates and your custom CA. Do not append the certificate directly to Fedora's generated system file: a package update or `update-ca-trust` may recreate it, and the change would affect other applications. When public certificates are updated, recreate the copy and append your custom certificate again. This procedure does not install the custom CA into the host trust store.

Prepare a dedicated directory on the host, e.g. `$HOME/certs`, containing the appropriate certificate file. The filename `ca-bundle.crt` is only an example. Uncomment `ca_bundle = "/certs/ca-bundle.crt"` in the example TOML and mount that directory read-only inside the container:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/certs:/certs:ro,z" \
  localhost/mdocs:0.1.0 config show
```

This example checks the visible configuration. It does not perform a TLS connection. When actually using a model service, Tika, or a web source, the container requires connectivity to that service.

Alternatively, set `MDOCS_CA_BUNDLE=/certs/ca-bundle.crt` and pass the variable with `-e MDOCS_CA_BUNDLE`. Keep the directory mounted in both cases.

`mdocs 0.1.0` creates a TLS context using `ssl.create_default_context(cafile=...)` when a custom CA file is specified. The specified file determines the trusted certificates in that context rather than automatically adding them to the default bundle. It does not modify the system CA file.

```mermaid
flowchart LR
    A{"ca_bundle set?"}
    A -->|No| B["Default TLS verification<br/>by HTTP client"]
    A -->|Yes| C["Trust based on<br/>specified PEM file"]
    B --> D["HTTPS connection"]
    C --> D
```

The setting applies to all HTTP clients created by `mdocs`: documentation retrieval, Tika, embeddings, and reranking. If all services in use have valid certificate chains signed by your trusted internal CA, the certificate of that CA alone may be sufficient. If `mdocs` also needs to access public HTTPS services, prepare a bundle containing the required public CAs and your internal CA.

The filename is arbitrary, but the file must contain the appropriate PEM certificates, not private keys. Do not mount an entire directory containing private keys. The container user must have appropriate read permissions.

If a custom bundle is no longer needed, remove `ca_bundle` from TOML and stop passing `MDOCS_CA_BUNDLE`. Do not use an empty path as a substitute. `mdocs 0.1.0` has no option to disable TLS verification. Setting up a certificate authority and generating certificates are outside the scope of this document.

For diagnostic examples using the tools image, including LiteLLM with a custom CA, see the [tutorial](TUTORIAL.md#93-tls-and-api-diagnostics-before-running-mdocs).

🟥 No CLI option for `ca_bundle`.

## 6. Search and parameter tuning

### 6.1. semantic and rerank

These boolean settings control automatic selection of the search path. An MCP client or CLI administrator can still specify a particular search mode.

| `semantic` | `rerank` | Expected behavior in `auto` mode |
| --- | --- | --- |
| `false` | `false` | BM25, without model services. |
| `true` | `false` | BM25 + vector search, with rankings combined using RRF if vector matches are available. |
| `false` | `true` | BM25 + reranking its candidates. |
| `true` | `true` | BM25 + vector search + RRF + optional reordering by the reranker. |

The table describes the intended path when services operate correctly and candidates are available. If they are unavailable, the program may fall back to an earlier ranking.

`mode=keyword` always skips model requests, regardless of the settings above. `mode=hybrid` attempts vector search regardless of `semantic`, while reranking still depends on `rerank`. If no vectors have been collected for the selected model or the embedding endpoint is unavailable, the program may preserve BM25 results. If the reranker fails, it preserves the earlier ranking.

Do not enable semantic mode expecting the settings alone to generate embeddings automatically during every ordinary indexing operation.

🟥 No direct CLI options for `semantic` or `rerank`. The `--mode` parameter selects the mode for the individual query but is not equivalent to these two settings.

### 6.2. embedding_batch and model identification

`embedding_batch` specifies the number of texts sent in a single request to the embedding service when generating missing embeddings. It is not the chunk size, the number of vectors returned by the search engine, or the model's task concurrency.

Increasing the value may reduce the number of HTTP requests, but also increases the size of each request and the load on the endpoint. If the service imposes limits on the number of inputs per request, model context, or total request size, reduce the batch size, for example:

```toml
embedding_batch = 8
```

Changing the batch size does not require existing embeddings to be recalculated. When embedding generation is run again, missing vectors are saved.

In `mdocs 0.1.0`, an embedding set is identified by the combination `embedding_url + embedding_model`. If you change the URL or model, generate missing embeddings for the new configuration (`mdocs embed`). There is no need to download the documentation again or rebuild the FTS5 index. Vectors for the old model remain stored.

Do not replace model weights under the same alias and URL, because `mdocs` will not detect the change. Equal vector dimensions do not guarantee compatible vector spaces. Changing only the reranker does not require regenerating embeddings.

🟥 No CLI option for `embedding_batch`.

### 6.3. candidate_k and result limit

Default: `40` candidates. Permitted range: `5–200`. Global parameter in `config.toml` or environment variable `MDOCS_CANDIDATE_K`:

```toml
candidate_k = 25
```

A candidate is an individual chunk found during a search, rather than a whole document. The `candidate_k` parameter determines how many of the best candidates `mdocs` retains during search before selecting results for the client. It is particularly important when reranking is enabled because it affects the number of fragments passed to the reranking model for evaluation.

**Example:** `candidate_k = 25`, hybrid search with reranking enabled, and the client requests at most `3` results (`--limit 3` in the CLI or `limit: 3` in MCP).

```mermaid
flowchart LR
    Q["Query"] --> B["BM25<br/>max. 25"]
    Q --> V["Vector search<br/>max. 25"]
    B --> R["RRF<br/>merge and select<br/>max. 25"]
    V --> R
    R --> T["Reranker<br/>score and sort"]
    T --> O["Max. 3 results"]
```

1. BM25 returns up to `25` chunks matching the query.
2. The embedding model creates a query vector. Then **`mdocs`**, not the model, compares it with available vectors in the SQLite database that meet the search criteria and retains up to `25` of the best matches.
3. RRF (Reciprocal Rank Fusion) combines both rankings. There may be up to `50` distinct chunks at this stage. If `10` chunks appear in both lists, `40` distinct candidates remain. Matches common to both lists receive a combined ranking score.
4. **Before reranking, `mdocs` limits the combined list to the `25` best candidates according to RRF.**
5. The reranker receives the texts of up to `25` chunks in a single HTTP request. It evaluates their relevance to the query; `mdocs` requests scores for all submitted fragments and sorts the returned results.
6. `mdocs` selects up to the first `3` results from that ranking. The additional response size limit ([`max_output_tokens`](#64-max_output_tokens)) may shorten returned fragments or reduce the number of returned results.

Thus, the reranker does not receive all `50` candidates to select `25` from them. It receives a list already limited by `mdocs` after RRF. If there are fewer matches in the database, the lists will be correspondingly shorter.

**Relationship between `candidate_k` and `limit`**

The effective candidate limit is `max(candidate_k, limit)`, i.e. the larger of the two values. This ensures that the number of candidates is not capped below the number of results requested by the client.

| `candidate_k` | Query `limit` | Max. candidates in each ranking and at reranker input | Max. results for the client |
| ---: | ---: | ---: | ---: |
| `25` | `3` | `25` | `3` |
| `25` | `10` | `25` | `10` |
| `25` | `30` | `30` | `30` |
| `40` (default) | `3` | `40` | `3` |

```mermaid
flowchart LR
    A["candidate_k = 25<br/>limit = 3, 10 or 30"] --> B{"limit > candidate_k?"}
    B -->|No: limit 3 or 10| C["k = 25"]
    B -->|Yes: limit 30| D["k = 30"]
    E["Default candidate_k = 40<br/>limit = 3"] --> F["k = 40"]
    C --> G["BM25 and vectors: up to k each<br/>RRF: up to k after merging"]
    D --> G
    F --> G
    G --> H{"Reranking enabled?"}
    H -->|Yes| I["Score up to k<br/>candidates"]
    H -->|No| J["Keep ranking"]
    I --> K["Return up to limit results"]
    J --> K
```

The diagram shows the decision `k = max(candidate_k, limit)` for all four rows of the table, followed by the hybrid search path. For `keyword`, the vector search, RRF, and reranking stages are skipped. Regardless of the path, the additional `max_output_tokens` budget may restrict the response.

The parameter also applies without a reranker. In `keyword` mode, `mdocs` retains the appropriate number of BM25 matches, selects results from them, and does not invoke any model. If reranking is enabled but semantic search in `auto` mode is disabled, the reranker evaluates candidates from BM25 alone.

**Choosing the candidate count**

| Value | Consequences |
| --- | --- |
| Too low | A relevant chunk may not make it into the list passed to the reranker. Even the best reranker cannot recover a fragment discarded earlier. |
| Too high | More text is sent to and evaluated by the reranker, potentially increasing latency, CPU/GPU load, memory consumption, and service costs. Risk of exceeding endpoint limits or timeouts. A larger list does not guarantee better results. |

Start with the default value of `40` and adjust it while comparing relevance and response times on representative queries. `mdocs 0.1.0` has no minimum relevance threshold, so a returned result is not guaranteed to contain the answer.

**Where is the actual limit imposed?**

- In `mdocs`, the maximum `candidate_k` value is `200`, while an individual query's `limit` may range from `1` to `100`. The value `200` is the program limit, not a guaranteed reranker capacity.
- The reranking service may have its own restrictions: maximum fragments per request, maximum scores returned, length of each input, total batch size, or HTTP request size. Hardware resources and time limits on the server and any intermediary gateway, such as LiteLLM, also matter.
- There is no universal candidate count supported by all rerankers. Check the limits of the particular model, server, and API. A longer chunk may mean more work for the reranker, even with the same number of candidates.

For example, if the endpoint accepts a maximum of `20` fragments in a single request, set `candidate_k` to no more than `20` and do not exceed `20` in the query's `limit` parameter. Otherwise, `mdocs` may send more fragments than the endpoint supports.

`mdocs 0.1.0` does not automatically detect these restrictions, split reranking requests into smaller batches, or automatically retry with fewer candidates after a rejection. If the endpoint returns an error or an invalid response, `mdocs` preserves the earlier ranking (RRF or BM25) and logs a warning. If the endpoint returns fewer valid scores than requested, the final list may be shorter. Other behaviors, such as truncating input text, depend on the particular service.

`candidate_k` does not limit the total number of vectors compared in SQLite during semantic search. It is also not a limit on the number of documents stored in the database or the LLM text generation `top-k` parameter.

🟥 No CLI option for `candidate_k`.

### 6.4. max_output_tokens

Default: `6000`. Permitted range: `512–30000`. Global parameter in `config.toml` or environment variable `MDOCS_MAX_OUTPUT_TOKENS`:

```toml
max_output_tokens = 6000
```

Despite its name, **in `mdocs 0.1.0` this is a limit on the size of the data returned by `mdocs`, not the number of language model tokens.** The program does not use any LLM tokenizer. It counts the bytes of the internal response serialized as compact JSON in UTF-8. The default value therefore represents a budget of `6000` bytes (approximately 6 kB).

For comparison, the text `aaaa` and the text `ąąąą` both contain four characters, but the first occupies 4 bytes and the second 8 bytes in UTF-8, even before adding JSON syntax. The number of model tokens, by contrast, depends on the model's tokenizer. These are three different units of measurement.

| Parameter | What does it limit? | At which stage? |
| --- | --- | --- |
| `chunk_chars` | Text length of one chunk in characters | Indexing |
| `candidate_k` | Number of candidates before result selection (including reranker input) | Search |
| `limit` | Maximum number of search results | After ranking |
| `max_output_tokens` | Size of internal response data (UTF-8 JSON bytes) | Preparing the response for the client |

Example from a local test of the `mdocs 0.1.0` code: one TXT document containing 1800 `a` characters, stored as a single chunk. For that same document, the retrieval function used by the `get` command returned:

| `max_output_tokens` | Returned chunk text (characters) | `truncated` | `next_char_offset` |
| ---: | ---: | --- | ---: |
| `6000` | `1800` | `false` | `0` |
| `1000` | `721` | `true` | `721` |
| `512` | `233` | `true` | `233` |

```mermaid
flowchart LR
    A["get_document<br/>doc_id = 1, offset = 0<br/>char_offset = 0"] --> B{"JSON budget"}
    B -->|6000| C["1800 characters<br/>truncated = false"]
    B -->|1000| D["721 characters<br/>truncated = true<br/>next_offset = 0<br/>next_char_offset = 721"]
    B -->|512| E["233 characters<br/>truncated = true<br/>next_offset = 0<br/>next_char_offset = 233"]
    D --> F["Client sends next request<br/>doc_id = 1, offset = 0<br/>char_offset = 721"]
    E --> G["Client sends next request<br/>doc_id = 1, offset = 0<br/>char_offset = 233"]
```

The MCP client or CLI user must send another request. If retrieval stops within the same chunk, pass the same `doc_id`, the chunk number from `next_offset` as `offset` (`0` in this example), and the previous response's `next_char_offset` as `char_offset`. If the server stops at a chunk boundary, `next_offset` may point to a different `ordinal`, so do not always force the same chunk number.

Example of the next CLI invocation for the response with a budget of `1000`:

```bash
mdocs get 1 --offset 0 --char-offset 721 --max-output-tokens 1000
```

The values `721` and `233` are not program constants: they depend on document metadata size, the characters used in the text, and the response structure. The document and its chunk still contain 1800 characters in the database. With a smaller budget, `mdocs` does not delete database text; it simply returns part of it. A subsequent call using the returned `next_offset` and `next_char_offset` allows retrieval to continue.

The limit operates similarly for `search`: after ranking, the program may shorten a `snippet` or return fewer results. If the budget is too small even for a result's metadata, that result may be skipped; `get` may report an insufficient-budget error.

The limit covers all internal response data, including metadata. It is not an exact size limit on the JSON-RPC envelope, MCP's additional text representation, or formatted `stdout` output. With long URIs and headings, metadata consumes more of the budget.

For an individual `search` or `get` request, you can specify `--max-output-tokens`. In MCP, the corresponding `max_output_tokens` argument is available in `search_docs` and `get_document`. In both cases, the effective value does not exceed the global limit.

For `list_sources` and `document_history`, the MCP tools use the global limit without an additional `max_output_tokens` argument. Use the returned pagination parameters. The CLI commands `sources`, `config show`, and the `index` and `embed` reports do not use this budget.

Increasing `max_output_tokens` does not increase the LLM context window, improve ranking, or increase the number of candidates evaluated by the reranker. It only allows more data to be returned from `mdocs` to the client. Larger responses may in turn consume more of the AI client's context.

## 7. MCP server access

### 7.1. Listening address and published port

The `http_host` and `http_port` settings apply to the server in `streamable-http` mode. The defaults are `127.0.0.1` and `8080`. They do not select the transport — to start HTTP, pass `serve --transport streamable-http`.

Example configuration inside a container:

```toml
http_host = "0.0.0.0"
http_port = 8080
```

```bash
podman run --rm --name mdocs-http-test \
  -v "$HOME/mdocs-test/data:/data:z" \
  -p 127.0.0.1:18087:8080 \
  localhost/mdocs:0.1.0 serve --transport streamable-http
```

In this example, the server listens on the container's interfaces, but the port is accessible only through the host's loopback interface. The client connects to `http://127.0.0.1:18087/mcp`. If the container's `http_port` differs, adjust the internal port in the Podman mapping.

> Changing `http_host` to `0.0.0.0` does not enable authentication. Version 0.1.0 has no built-in authorization for MCP clients. Do not publish the port on an untrusted network. Remote access requires separate access control mechanisms. All active documents and retained revisions in the database may be accessible to a client with access to the tools.

### 7.2. Allowed Host and Origin

DNS rebinding protection is enabled. The program adds the following values to the SDK's lists:

| Header | Values always permitted by the default rules |
| --- | --- |
| `Host` | `127.0.0.1:*`, `localhost:*`, `[::1]:*` |
| `Origin` | `http://127.0.0.1:*`, `http://localhost:*` |

- `http_allowed_hosts` specifies additional allowed values of the HTTP `Host` header, i.e. the server address or name visible to the client, not the client's IP address. An empty list retains only the default values in the table.
- `http_allowed_origins` specifies additional allowed values of `Origin`, i.e. the origin of a browser application (scheme, host, and port). An empty list retains the default values in the table; if there is no `Origin` header, this check is not performed.

The `:*` form matches any port for a specific name or address; it does not allow arbitrary hosts. If a client sends a different `Host` header, configure an additional value. Similarly, if a browser client sends an `Origin` header, its value must match the allowed origins list. The `Origin` header may be absent.

Example additional values for a trusted local environment:

```toml
http_allowed_hosts = ["mdocs.example.internal:18087"]
http_allowed_origins = ["https://client.example.internal"]
```

Corresponding environment variables:

```bash
export MDOCS_HTTP_ALLOWED_HOSTS='["mdocs.example.internal:18087"]'
export MDOCS_HTTP_ALLOWED_ORIGINS='["https://client.example.internal"]'
```

For `Host`, specify the actual header value (name or address, with the port if present), without the scheme or `/mcp` path. For `Origin`, specify the actual value containing the scheme, host, and optional port, without a URL path. These examples are not DNS rules, do not configure a reverse proxy or open ports, and do not constitute a client permissions list. Do not confuse these header checks with authentication, firewall rules, or CORS configuration.

🟥 No CLI options for `http_allowed_hosts` or `http_allowed_origins`.

For more information about exposing MCP, see the [MCP reference](MCP-REFERENCE.md) and [Deployment](DEPLOYMENT.md).

### 7.3. Approving additional model endpoints

The MCP tool `search_docs` lets the client supply the `embedding_endpoint` and `rerank_endpoint` arguments. By default, only the currently configured `embedding_url` and `rerank_url` addresses are permitted. Additional URLs must be explicitly permitted:

- `allowed_embedding_urls`: additional embedding service URLs that a client may specify via `embedding_endpoint`. An empty list permits only the configured `embedding_url`.
- `allowed_rerank_urls`: additional reranker URLs that a client may specify via `rerank_endpoint`. An empty list permits only the configured `rerank_url`.

These are not model lists or model selection mechanisms — they only change the URL.

```toml
allowed_embedding_urls = [
    "https://second-models.example.internal/v1/embeddings",
]
allowed_rerank_urls = [
    "https://second-models.example.internal/rerank",
]
```

```mermaid
flowchart LR
    A["search_docs request"] --> B{"URL override?"}
    B -->|No| C["Configured URL"]
    B -->|Yes| D{"Exact approved URL?"}
    D -->|Yes| E["Use supplied URL"]
    D -->|No| F["Reject call"]
```

Override matching is exact; the allowlists are not URL patterns or prefix lists. For an unapproved address, the tool returns the error `endpoint override is not approved by the administrator` before attempting a request to that address. If both allowlists remain empty, MCP still permits the normal configuration.

Allowlists apply only to model endpoint overrides through MCP. They do not restrict the administrator's CLI or all outgoing connections from the container. They do not configure the web crawler's scope (which is controlled by `allowed_paths` and the source origin restriction, among other settings).

> Allowing an additional endpoint means that the server may send query data to it, and for reranking also candidate text, as well as the configured API key. Permit only trusted, controlled services. The allowlist itself does not ensure embedding model compatibility — a different URL and model name pair requires preparation of the corresponding vectors.

#### Model compatibility when overriding URLs

`search_docs` changes the URL only; `embedding_model` and `rerank_model` remain as specified in the server configuration. The alternative endpoint must support the appropriate protocol and the configured model alias.

In the case of embeddings, a model with different weights or technology may produce an incompatible vector space even when the number of dimensions is identical. Moreover, `mdocs 0.1.0` identifies a stored set of embeddings by the pair `embedding_url + embedding_model`. A different URL therefore requires preparing embeddings for that pair even if the same model runs at both addresses. Before using an alternative URL, the administrator should generate missing embeddings, for example:

```bash
mdocs embed --embedding-endpoint https://second-models.example.internal/v1/embeddings
```

The command uses the model from the current configuration. If the alternative model requires a different alias, prepare a separate configuration (including the model name); the MCP argument does not allow changing the alias. Do not replace weights under the same URL and alias — the program does not recognize this change and may therefore use old, incompatible vectors. When matching vectors are missing for the alternative URL, standard search may preserve the BM25 ranking. The allowlist itself does not generate embeddings.

The reranker works differently: it evaluates candidate text during each query. Changing its model or URL does not require recalculating stored embeddings. The required protocol, model alias, and service limits must still be compatible.

🟥 No CLI options for the `allowed_embedding_urls` or `allowed_rerank_urls` lists. Administrator CLI options for specifying a particular URL do not replace these lists.

## 8. Example configurations

The following examples are simplified variants of the complete configuration at the start of this document, covering three typical scenarios. Choose one and adapt the paths, URLs, and source scopes. Do not paste all variants into the same file, because they contain duplicate global keys.

### 8.1. Local documentation without additional services

The simplest configuration: text and Markdown files, `keyword` search, a local source, and an MCP server. No web access, Tika, or model services.

```toml
semantic = false
rerank = false

chunk_chars = 3600
max_output_tokens = 6000

[[sources]]
name = "homelab"
kind = "local"
location = "/docs"
version = "1.0"
```

For indexing:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/mdocs-test/docs:/docs:ro,z" \
  localhost/mdocs:0.1.0 index --source homelab
```

Subsequent searches or the MCP server in `STDIO` mode do not require access to the original documentation directory, since the processed text is already stored in the database. They can run with `--network none`. For an HTTP server, the client obviously requires connectivity to the MCP endpoint, but no external model services are needed.

### 8.2. Extracting PDF and Office documents via Tika

```toml
semantic = false
rerank = false

tika_url = "http://tika.example.internal:9998/tika"
timeout = 60.0
max_download_bytes = 33554432

[[sources]]
name = "office"
kind = "local"
location = "/binary"
```

The `timeout` value is an example of increasing the limit for extraction. Adjust it to the performance of your Tika service. Mount the appropriate directory at `/binary` and provide connectivity to Tika:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/mdocs-test/binary:/binary:ro,z" \
  localhost/mdocs:0.1.0 index --source office
```

Tika may run in the same dedicated Podman network without publishing a port on the host. If you configure your environment this way, include the appropriate Podman `--network` option in the command and adapt the URL to the container name, as explained in the [tutorial](TUTORIAL.md#71-requirements-and-service-availability).

### 8.3. Hybrid search with reranking

An example configuration using optional models exposed through LiteLLM. The model aliases are from actual tests; the hostname is an example.

```toml
semantic = true
rerank = true

embedding_url = "https://models.example.internal/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"
rerank_url = "https://models.example.internal/rerank"
rerank_model = "Qwen3-Reranker-4b"

candidate_k = 40
embedding_batch = 16
chunk_chars = 3600
max_output_tokens = 6000

# Uncomment if a custom CA bundle is required.
# ca_bundle = "/certs/ca-bundle.crt"

[[sources]]
name = "homelab"
kind = "local"
location = "/docs"
version = "1.0"
```

First, prepare the API key if the service requires one and, optionally, a custom CA bundle as described in [section 5](#5-optional-services-tls-and-api-key). The following invocation assumes that documents have already been indexed and the default TLS trust is sufficient:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_API_KEY \
  localhost/mdocs:0.1.0 embed
```

If `ca_bundle` was uncommented, mount the certificates at the specified path in all containers that access HTTPS services. Generating missing embeddings does not modify the configuration file.

Then test search:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_API_KEY \
  localhost/mdocs:0.1.0 \
  search --source homelab --version 1.0 --mode auto --limit 3 \
    -- "resilience against simultaneous drive failures"
```

With correct configuration and available semantic candidates, the expected `method` is `rrf+rerank`. To disable only reranking, set `rerank = false`. Hybrid search will remain available, and regenerating embeddings will not be necessary.

## 9. Applying changes and diagnostics

### 9.1. When do changes take effect?

Every new CLI invocation loads the configuration from scratch. The MCP server loads it at startup and then uses that configuration when handling requests. Version 0.1.0 does not automatically reload the running server's TOML file.

| Change | Required action |
| --- | --- |
| HTTP address, port, or `Host/Origin` lists | Restart the server with the new configuration and, if necessary, adjust port mapping or gateway configuration. |
| `semantic`, `rerank`, `candidate_k`, `max_output_tokens` | For a running server: restart with the new configuration. No document reindexing. |
| Embedding model or endpoint | Generate vectors for the new URL and model pair. Switch the server configuration. |
| Reranking model or endpoint | Switch the server configuration. Do not regenerate embeddings solely for this reason. |
| `embedding_batch` | A new `embed` or `index --embed` invocation uses the new value. No need to recalculate previous vectors. |
| API key, CA bundle, or `timeout` | Use the new settings in subsequent invocations; restart the server if it uses them. |
| Source definitions, content acquisition limits, `tika_url` | Run indexing again for the relevant sources. They do not automatically change content already stored in the database. |
| `chunk_chars` | Reindex all documents that should use the new length; run `embed` if necessary. |
| `db_path` | Use a different database file for subsequent processes or restart the server with the chosen path. This does not automatically migrate data. |
| Updating documentation in the same database (`index`, `--sync`, `embed`) | Does not require restarting a server using that database. |

When changing a running server's configuration, use the restart procedure appropriate for your deployment method (`STDIO`, Podman, ToolHive). Setting new environment variables in another terminal does not modify the environment of an already running process.

### 9.2. Checking the effective configuration

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 config show
```

If normal operations pass additional variables to the container or mount different TOML files and certificates, include those same options in the diagnostic invocation. `config show` alone does not download documentation, generate vectors, or confirm service availability.

You can also read selected parameters in a running container:

```bash
podman exec mdocs-http-test mdocs config show | jq '{
  db_path,
  semantic,
  rerank,
  embedding_url,
  embedding_model,
  rerank_url,
  rerank_model,
  ca_bundle
}'
```

A process started using `podman exec` uses the container's configuration but does not inherit one-time CLI options used to start the server. To confirm, for example, the port passed to the server through `--port`, also check its startup parameters and logs. Do not display the entire process environment to diagnose the API key; `config show` masks this field.

### 9.3. Common problems

| Symptom | What to check |
| --- | --- |
| TOML change is not visible | Selected file (`MDOCS_CONFIG` / `--config`), `/data` mount, and higher-priority environment variables. |
| Empty database after a configuration change | Effective `db_path` and mount of the existing directory. `mdocs` may create a new database at an incorrectly specified path. |
| Expected sources missing from `config show` | Placement of `[[sources]]` tables, `MDOCS_SOURCES`, field names, and JSON validity. |
| `config show` returns `ValidationError` or `SettingsError` | Typos in global keys, numeric types and ranges, JSON list format. |
| Empty API key or `HTTP 401` | Whether the variable was actually passed to the container or child process and whether an empty value replaced the configuration. |
| SSL certificate error | Correct CA chain, path inside the container, mount, and permissions; do not disable TLS verification. |
| No vector results in `auto` mode | `semantic` value, matching URL and model alias for stored embeddings, service availability, and the result of `embed`. |
| Results without reranking | `rerank` value, search mode, endpoint availability, and fallback messages. |
| HTTP response `Invalid Host header` / `Invalid Origin header` | Actual header values and the corresponding `http_allowed_hosts` and `http_allowed_origins` lists. |
| `Endpoint override is not approved by the administrator` | Endpoint values supplied by the MCP client and the corresponding allowlists. Do not add arbitrary addresses to the lists. |

For further diagnostics, see [Troubleshooting](TROUBLESHOOTING.md). Commands and their parameters are described in the [CLI reference](CLI-REFERENCE.md).

---

This document is based on the configuration, source code, and tests of `mdocs 0.1.0`. Default values, limits, response formats, and configuration behavior refer to this version.
