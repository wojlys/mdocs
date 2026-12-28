[Back to README](../README.md)

# Validation — mdocs 0.1.0

This document describes the scope of verification of `mdocs 0.1.0`, results from tests performed during application and documentation development, and procedures for reproducing the most important tests in your own environment.

The automated test suite can run without access to Apache Tika, AI models, ToolHive, LiteLLM or Open WebUI. Integration tests with those services form a separate stage.

## Table of contents

- [1. Scope of verification](#1-scope-of-verification)
- [2. Automated tests](#2-automated-tests)
- [3. CLI control test](#3-cli-control-test)
- [4. Indexing and extraction tests](#4-indexing-and-extraction-tests)
- [5. Search mechanism tests](#5-search-mechanism-tests)
- [6. MCP and integration tests](#6-mcp-and-integration-tests)
- [7. Live documentation update tests](#7-live-documentation-update-tests)
- [8. Backup and database integrity](#8-backup-and-database-integrity)
- [9. Security and error handling checks](#9-security-and-error-handling-checks)
- [10. CI and release tests](#10-ci-and-release-tests)
- [11. Areas not yet verified](#11-areas-not-yet-verified)

## 1. Scope of verification

Three complementary approaches were prepared to verify the application's behavior.

```mermaid
flowchart LR
    A["Source code<br/>pytest + ruff"] --> B["Use cases<br/>CLI, SQLite, MCP"]
    B --> C["Integrations<br/>actual services"]
    C --> D["Operation assessment<br/>in the environment"]
```

| Level | What is checked | Requirements |
| --- | --- | --- |
| Automated | Application functions, interaction between modules, HTTP and MCP contracts | Python, `uv`, project dependencies |
| Local control | CLI commands, data persistence, basic search and the MCP server | Python or a custom-built container image |
| Integration | Real binary extraction, models, MCP gateway, AI clients | Working optional services, depending on the case |

The following terms are used throughout this document:

- **Automated** — a case executed by `pytest` using prepared test data.
- **Real-world** — a case executed with the actual service or client, rather than a simulation.
- **To be performed** — a proposed test whose result has not yet been confirmed.

Passing an integration test with one model, MCP client or release of a service does not establish compatibility with every implementation. Results apply to the specific configurations tested.

### 1.1. Environments used for testing

| Component | Version or characteristics |
| --- | --- |
| Application | `mdocs 0.1.0` |
| Python | `3.12.16` in the automated environment; `python:3.12-slim` base image |
| Dependency management | `uv 0.13.15` |
| Pytest | `9.2.0` |
| MCP Python SDK | `1.30.0` in the automated environment |
| Container runtime | Rootless Podman in a Linux environment with active SELinux |
| Apache Tika Server | `3.4.0` |
| Embedding model | `Qwen3-Embedding-0.6b`, a response containing 1,024 dimensions |
| Reranker | `Qwen3-Reranker-4b` |
| ToolHive | `0.80.0` |
| LiteLLM | `1.115.0` |
| MCP clients | MCP Inspector, repository Python client and Open WebUI |

Optional component versions indicate what was used while preparing this documentation; they are not a list of minimum requirements. The language model used by the AI client is independent of the embedding and reranking models.

In integration tests, services ran on hosts on a private network. Reproducing a particular network topology is not required. Example deployments are described in [Deployment](DEPLOYMENT.md).

## 2. Automated tests

The `tests/test_mdocs.py` file contains 14 test cases covering internal functions, interaction between modules and actual MCP connections.

### 2.1. Running the tests

From the repository root:

```bash
uv sync --locked --python 3.12
uv run --locked ruff check .
uv run --locked pytest -q
```

The `--locked` option requires `uv.lock` to match the project configuration; it does not update the resolved dependencies during testing. By default, `uv sync` also installs the development dependency group containing `pytest` and `ruff`.

If the project environment and dependency cache have already been prepared, offline mode can be used:

```bash
uv sync --locked --offline
uv run --locked --offline pytest -q
```

In offline mode, a missing cached dependency indicates an environment preparation error rather than a failed functional test.

Run the tests in a separate environment, without the configuration used by a real production server. The typical tests create databases in temporary directories, but unnecessary `MDOCS_*` environment variables may change their settings. MCP and simulated HTTP service tests require the ability to open local loopback network sockets.

### 2.2. Result

The initial automated checks were performed on December 24, 2026 while preparing version `0.1.0`.

The tests were repeated on December 28, 2026 while preparing this document, with the following result:

```text
======================== 14 passed, 1 warning in 9.41s =========================
```

`ruff check .` produced:

```text
All checks passed!
```

The warning concerned the optional PySocks dependency used by `urllib3`:

```text
DependencyWarning: SOCKS support in urllib3 requires the installation
of optional dependencies: specifically, PySocks.
```

It did not cause test failures. The HTTP fixture uses local loopback connections. HTTPX SOCKS support is available in the project, but this test suite does not verify complete operation through an external SOCKS proxy.

Execution time depends on the system, running processes and environment performance. It is not a search benchmark or a guaranteed test execution time.

### 2.3. Test list

| Name in `tests/test_mdocs.py` | Behavior checked | Result |
| --- | --- | --- |
| `test_config` | Precedence of an explicit parameter passed to the configuration function, environment variable and TOML | PASS |
| `test_chunking` | Maximum chunk size, Markdown heading hierarchy, ignoring headings inside code blocks | PASS |
| `test_lifecycle` | Initial indexing, unchanged document, revision, deactivation through synchronization, FTS5, old revision retrieval, index rebuilding and backup | PASS |
| `test_output_budget` | Response size limit, no matches, invalid query and nonexistent document | PASS |
| `test_pagination` | Reading a long document with a 512-byte budget and reconstructing the full contents through subsequent requests | PASS |
| `test_archive` | ZIP indexing and rejection of an entry attempting to escape the archive directory | PASS |
| `test_sync_failure_keeps_previous` | Preservation of previously active documents when a local `--sync` scan fails | PASS |
| `test_remote_ingestion` | Sphinx v2 inventory, page and anchored object indexing, URL scope, Tika PUT contract | PASS |
| `test_hybrid` | Filling in missing embeddings, repeated generation without new data, RRF, reranking and fallback to BM25 when services fail | PASS |
| `test_cli` | Version, configuration initialization and retrieval, indexing, exit codes for successful, empty and invalid searches | PASS |
| `test_stdio` | Actual MCP SDK session over STDIO, all four tools, schema and error handling | PASS |
| `test_streamable_http` | Actual MCP SDK session over Streamable HTTP on a local port, equivalent tool checks | PASS |
| `test_tar_archive_and_root` | TAR.GZ indexing with a root directory entry `.` and a file with the `./` prefix | PASS |
| `test_sphinx_inventory_limits` | Rejection of an invalid inventory and of data exceeding the decompression limit | PASS |

The table describes 14 test functions. Each function may contain multiple assertions. No code coverage percentage is reported because coverage was not measured.

### 2.4. Testing an individual area

```bash
uv run --locked pytest -v tests/test_mdocs.py::test_hybrid
uv run --locked pytest -v tests/test_mdocs.py::test_pagination
uv run --locked pytest -v tests/test_mdocs.py::test_stdio \
  tests/test_mdocs.py::test_streamable_http
```

List discovered tests without running them:

```bash
uv run --locked pytest --collect-only -q
```

### 2.5. How external services are tested

```mermaid
flowchart LR
    A["pytest"] --> B["mdocs<br/>actual code"]
    B --> C[("SQLite<br/>temporary database")]
    B <-->|"HTTP loopback"| D["HTTP fixture<br/>controlled responses"]
    D --> E["Web + Sphinx<br/>Tika PUT"]
    D --> F["Embeddings<br/>Rerank / HTTP 503"]
```

The HTTP server started by the test suite listens on `127.0.0.1` on an automatically assigned available port. It returns prepared HTML documents, a compressed Sphinx v2 inventory, text in response to a PUT request, and predictable embedding and reranking responses.

For the Tika test, the local server returns prepared text. It does not actually extract the uploaded PDF. For embeddings, it returns two-dimensional vectors selected according to test terms. The reranking test returns a predetermined order and `relevance_score` values.

This mechanism checks data flow and the response contract, not the quality of extraction, an AI model or a commercial service's ranking. Real-world tests are described in sections 4–7.

The two MCP tests use the actual SDK and launch `mdocs serve` in a separate process, not a simulated server returning JSON responses.

## 3. CLI control test

The following example works independently of previously indexed documentation. It was additionally performed on December 28, 2026, using a fresh database for this document.

### 3.1. Preparing the database

In Bash, from the repository root, with the `uv` environment ready:

```bash
export TEST_DIR="$(mktemp -d)"
export MDOCS_DB_PATH="$TEST_DIR/test.sqlite3"
export MDOCS_CONFIG="$TEST_DIR/config.toml"
export MDOCS_SEMANTIC=false
export MDOCS_RERANK=false

mkdir "$TEST_DIR/docs"

printf 'The firewall controls traffic between network zones.\nservicemarkeralpha\n' \
  > "$TEST_DIR/docs/network.txt"

printf 'Storage uses redundant mirrors.\n' \
  > "$TEST_DIR/docs/storage.txt"

uv run --locked mdocs config init
uv run --locked mdocs db init
```

Prepare a separate shell for the test so these variables do not override the settings of your regular environment. Run the remaining commands in this section in the same session.

The value `baseline` is a textual documentation version label, not the version of the program itself.

### 3.2. Initial and repeated indexing

```bash
uv run --locked mdocs index "$TEST_DIR/docs" \
  --source validation --version baseline
```

Result:

```json
{
  "source": "validation",
  "version": "baseline",
  "added": 2,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

Run the same command again without modifying file contents. It should return `added: 0`, `updated: 0` and `unchanged: 2`.

### 3.3. Search and no results

```bash
uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- firewall
```

The test returned one match for `network.txt`: `method: "bm25"`, `revision: 1` and `returned: 1`.

```bash
uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- absenttermxyz

echo "Exit status: $?"
```

Response:

```json
{
  "results": [],
  "truncated": false,
  "returned": 0
}
```

Exit status: `3`. If running the test in a script with `set -e`, explicitly handle status `3` as an expected result; otherwise, the shell may terminate the entire script.

### 3.4. Content changes and synchronization

Modify the first file and remove the second, which belongs exclusively to the prepared test collection:

```bash
printf 'The firewall controls traffic between network zones.\nservicemarkerbeta\n' \
  > "$TEST_DIR/docs/network.txt"

rm "$TEST_DIR/docs/storage.txt"

uv run --locked mdocs index "$TEST_DIR/docs" \
  --source validation --version baseline --sync
```

Result:

```json
{
  "source": "validation",
  "version": "baseline",
  "added": 0,
  "updated": 1,
  "unchanged": 0,
  "removed": 1,
  "errors": [],
  "complete": true
}
```

```bash
uv run --locked mdocs db stats
```

Result:

```json
{
  "active_documents": 1,
  "revisions": 3,
  "chunks": 3,
  "embeddings": 0
}
```

Two revisions belong to `network.txt`, and one to the removed `storage.txt` file. Only the new revision of the first document is active.

```bash
uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- servicemarkeralpha

uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- servicemarkerbeta
```

The first query returns an empty result, and the second returns one match with `revision: 2`. In the test, the older revision had `doc_id = 1` and the new revision had `doc_id = 3`.

```bash
uv run --locked mdocs get 1
```

The result contained `revision: 1`, `active: 0` and the old text `servicemarkeralpha`. Use the actual returned ID if repeating this test on a non-empty database.

This test confirms that updating a document and removing a document from the source do not physically remove historical revisions from the database.

### 3.5. Control backup

Continue in the same test directory:

```bash
uv run --locked mdocs db backup "$TEST_DIR/backup.sqlite3"
uv run --locked mdocs db rebuild

MDOCS_DB_PATH="$TEST_DIR/backup.sqlite3" \
  uv run --locked mdocs db stats
```

Checking the backup returned the same values: one active document, three revisions, three chunks and zero embeddings. The rebuild command returned `FTS5 rebuilt`.

The backup was created using SQLite's backup mechanism, rather than copying only the database file of a running WAL database.

Close the test shell after completing all checks. Keep the temporary directory for analysis or remove it manually after ensuring that no application instance uses it.

## 4. Indexing and extraction tests

In addition to the HTTP fixture and documents generated by automated tests, real files and sources were used while preparing the documentation.

| Source type | Automated | Real-world | What was confirmed |
| --- | --- | --- | --- |
| TXT | Yes | Yes | Indexing, searching and revisions |
| Markdown | Yes | Yes | Headings, chunks and searching |
| HTML via the web | Yes, as part of Sphinx | Yes | Retrieval and text extraction |
| Sphinx | Yes | Yes | v2 inventory, pages and objects with URIs |
| ZIP | Yes | Yes | Indexing supported entries |
| TAR.GZ | Yes | Yes | Indexing files from an archive |
| PDF | Simulated Tika endpoint | Yes | Text extraction and search |
| DOCX, XLSX, PPTX | Not individually in the automated suite | Yes | Text extraction and search |

Successful indexing is not established by `added: 1` alone. Search for expected content and check whether the result specifies the correct URI, namespace and version.

### 4.1. Sphinx Inventory

Tests using real Python documentation version `3.13` verified inventory retrieval and searching for documentation objects. One test namespace contained 77 active documents generated from pages and inventory entries within the selected indexing scope.

This does not mean that 77 HTML pages or the entire Python documentation were downloaded. Individual objects with anchored URIs may also be indexed.

Procedure: [Tutorial — Sphinx documentation](TUTORIAL.md#5-sphinx-documentation).

### 4.2. Archives

In real-world tests, documents from the same source files were indexed in independent namespaces for ZIP and TAR.GZ. Finding the contents in both namespaces confirmed extraction of documents from both archive types.

For ZIP, an additional automated test confirms rejection of a prohibited entry path. This is not a comprehensive security test of every archive format.

Procedure: [Tutorial — Indexing archives](TUTORIAL.md#6-indexing-archives).

### 4.3. PDF and Office via Apache Tika

A real Tika service enabled text indexing from PDF, DOCX, XLSX and PPTX files. Searches within the individual documents were checked, not just the service's HTTP response.

In a separate test involving a larger PDF, the public VyOS `rolling` documentation spanning 2,561 pages was used. Before this test, the database contained one Markdown document and four chunks. After indexing the PDF, the result was:

```json
{
  "active_documents": 2,
  "revisions": 2,
  "chunks": 1463,
  "embeddings": 0
}
```

The PDF produced 1,459 chunks, subsequently searched through MCP in keyword mode. The absence of embeddings confirms that searching this document did not require a model service.

The number of chunks depends on the PDF edition, text returned by Tika and `chunk_chars` value. This case is not a measurement of the maximum supported document size.

The test also covered unavailability of the Tika service. The expected behavior is an indexing error for a document requiring that service, not generation of substitute, nonexistent content.

Procedures:

- [Tutorial — PDF and Office via Apache Tika](TUTORIAL.md#7-pdf-and-office-via-apache-tika).
- [Deployment — Indexing VyOS documentation](DEPLOYMENT.md#41-indexing-vyos-documentation).

## 5. Search mechanism tests

### 5.1. Comparing modes

The test used a text document containing the sentence:

```text
The HDD pool uses RAIDZ2 redundancy.
```

and the query:

```text
resilience against simultaneous drive failures
```

The query does not contain the term `RAIDZ2`, making it useful for checking the difference between lexical matching and vector search.

| Case | Observed result |
| --- | --- |
| `keyword`, query `RAIDZ2` | Document match, `method: "bm25"` |
| `hybrid` with a working embedding service and compatible vectors | Document found despite the query being phrased differently |
| `hybrid` with reranking enabled and operational | `method: "rrf+rerank"`; RAIDZ2 document ranked highest in the filtered results |
| `hybrid` when vector search is unavailable | Fallback to BM25 candidates; the query may return no matches |
| `keyword` without model services | Local full-text search continues to work |

Hybrid search results were obtained both through the CLI directly inside the container and through the MCP gateway. Example results are described in the [Tutorial](TUTORIAL.md#9-semantic-search-and-reranking) and [Deployment](DEPLOYMENT.md#6-optional-semantic-search-and-reranking).

In the reranker test, in addition to the relevant document, passages unrelated to RAIDZ2 appeared with much lower ranking values. This is expected in the absence of a minimum relevance threshold: `limit` restricts the result count, but does not automatically discard all weak candidates.

We do not use `score` values to compare the accuracy of BM25, RRF and reranking across models.

### 5.2. Filling in missing embeddings

The following workflow was checked in automated and real-world tests:

```mermaid
flowchart LR
    A["Indexing"] --> B["embed<br/>new vectors"]
    B --> C["embed again<br/>0 new"]
    C --> D["Updating<br/>document"]
    D --> E["embed<br/>new revision vectors"]
```

Criteria confirming operation:

- the initial `embed` invocation creates missing vectors for active chunks;
- a repeated invocation with no changes does not create duplicate vectors for the same `model_key`;
- after a document changes, embeddings can be filled in for the new active revision without recalculating other compatible vectors.

Setting `semantic = true` alone is not sufficient for vector search across the entire collection. Compatible vectors must exist for each active revision.

Procedure: [Tutorial — Semantic search and reranking](TUTORIAL.md#9-semantic-search-and-reranking).

### 5.3. Fallback mechanisms

When the embedding endpoint was unavailable, the actual server emitted:

```text
WARNING mdocs.retrieval: Semantic retrieval unavailable (ConnectError); using BM25
```

The MCP operation could still complete successfully with zero results. This indicated that search had executed its available full-text component, but the query did not match terms in the index.

When checking fallback behavior, use a term known to exist in a document so that BM25 search after loss of the embedding service can be confirmed. Checking only `isError: false` is insufficient.

If the reranker fails, correct behavior is returning the available pre-reranking order without adding the `+rerank` suffix to the `method` field.

The automated test simulates simultaneous unavailability of both services and confirms the BM25 result. It is not a separate measurement of timeout duration or a test of every HTTP failure mode.

## 6. MCP and integration tests

### 6.1. Tool scope

Both automated MCP tests initialize a session, retrieve the tool list and invoke all four operations:

| Tool | Check |
| --- | --- |
| `list_sources` | Correct response to a call without arguments |
| `search_docs` | Finding an existing term, presence of the `limit` parameter schema and rejection of a value above the permitted range |
| `get_document` | Retrieval of contents for the returned ID and an error for a nonexistent ID |
| `document_history` | Correct response for an existing ID |

Rejection of an unapproved `embedding_endpoint` is additionally checked. The test confirms that the tools discovered by the SDK match the above list exactly.

### 6.2. Integration matrix

| Scenario | Transport to `mdocs` | Test type | Result |
| --- | --- | --- | --- |
| MCP SDK client → application process | STDIO | Automated, actual connection | PASS |
| MCP SDK client → application process | Streamable HTTP | Automated, actual connection | PASS |
| MCP Inspector → application | STDIO | Real-world | PASS |
| MCP Inspector → standalone container | Streamable HTTP | Real-world | PASS |
| Python client → standalone container | Streamable HTTP | Real-world | PASS |
| Python client → ToolHive proxy → application | STDIO between ToolHive and application | Real-world | PASS |
| LiteLLM → ToolHive proxy → application | STDIO between ToolHive and application | Real-world | PASS |
| Open WebUI → direct server | Streamable HTTP | Real-world | PASS |

With ToolHive, the client connects to its proxy over Streamable HTTP while the `mdocs` process runs in STDIO mode. With LiteLLM, the gateway's REST interface for invoking registered tools was also checked.

### 6.3. Standalone server and MCP Inspector

MCP Inspector testing confirmed tool discovery and correct invocations. Checks also included `get_document` with a nonexistent ID, rejection of an unapproved endpoint override, hybrid search and retrieval of an inactive revision.

Test screenshots are available in the [Tutorial — MCP Inspector tests](TUTORIAL.md#11-mcp-inspector-tests--stdio) and the [Streamable HTTP section](TUTORIAL.md#12-mcp-inspector-tests--streamable-http).

To repeat the test without a graphical interface, use the program provided in the repository:

```bash
uv run --locked python examples/mcp_client.py 127.0.0.1:8080
```

Example client commands:

```text
/sources
/source networking
/version 1.0
/mode keyword
firewall
```

This test assumes that `network.md` has been prepared and the server started according to [Deployment](DEPLOYMENT.md#3-scenario-1--standalone-mcp-server). For `/get` and `/history`, use an ID actually returned by search.

### 6.4. ToolHive and LiteLLM

During the test, ToolHive managed the application container. The following were confirmed:

- running process and reachable proxy address;
- connection through the direct diagnostic client;
- server registration in LiteLLM and discovery of four tools;
- invocation of all four tools through the LiteLLM REST interface;
- keyword search with a `bm25` result;
- hybrid search with an `rrf+rerank` result after correct configuration of model services;
- availability of added and updated documentation while the server was running.

Success was not determined merely by receiving HTTP status `200`. For each call, tool response data was examined, including `isError`, fields in `structuredContent` and the search method.

Successful `list_sources`, for example, confirms server communication and access to documentation. It does not yet verify `mdocs` access to models.

Deployment and reproduction procedure: [ToolHive and LiteLLM](DEPLOYMENT.md#5-scenario-3--toolhive-and-litellm).

### 6.5. Open WebUI and an actual AI model

The direct Open WebUI integration tests used the indexed VyOS documentation PDF described in section 4.3. Neither embeddings nor reranking was enabled.

The model was asked about configuring a WireGuard site-to-site VPN based on documentation from the `vyos` namespace. The following were checked:

1. Establishing the connection and discovering tools.
2. Enabling the `mdocs` tool in the conversation.
3. Calling `search_docs` with the filter `source = "vyos"`.
4. Two additional `get_document` calls.
5. A model response referring to the document ID and chunk ordinals.

Screenshots of configuration and the actual invocation trace are available in [Deployment — Open WebUI integration](DEPLOYMENT.md#4-scenario-2--open-webui-integration).

The test confirms that the model can find passages and retrieve their contents through subsequent calls, using only BM25 search. The generated VPN configuration was not verified on operating routers, and we do not treat it as a tested network deployment.

Completeness of language model responses was not quantitatively evaluated. Tool choice and the number of subsequent calls depend on the client and model. A successful MCP test does not guarantee a correct language response.

## 7. Live documentation update tests

One project goal is to index and update documentation through a separate CLI process without restarting a running MCP server.

```mermaid
sequenceDiagram
    participant K as MCP client
    participant S as mdocs server
    participant D as SQLite
    participant I as CLI index
    K->>S: search_docs (old term)
    S->>D: Read revision 1
    D-->>S: Result
    S-->>K: Result over MCP
    I->>D: New revision, deactivate old revision
    K->>S: search_docs (new term)
    S->>D: Read revision 2
    D-->>S: New result
    S-->>K: New result over MCP
    K->>S: document_history / get_document
    S->>D: Read both revisions
    D-->>S: History and contents
    S-->>K: History and contents
```

In the real-world environment, the test was performed in the `deployment-live-test` namespace with `version = "1.0"`. The initial document contained the phrase `liveindexprobe`; after an update it was replaced with `liveindexprobeupdated`.

| Operation performed without restarting the server | Observed result |
| --- | --- |
| Initial indexing | `added: 1`, `complete: true` |
| Search for `liveindexprobe` | One match, `revision: 1` |
| Change and reindexing | `updated: 1`, `complete: true` |
| Search for old phrase | `returned: 0` |
| Search for new phrase | `returned: 1`, `revision: 2` |
| History retrieval | Both revisions, with different IDs and active status |
| Previous revision retrieval by ID | Historical contents still available |

The test returned ID `95` for the first revision and `96` for the second. Identifiers depend on the particular database and are not expected numerical results when repeating the test on a new database.

The search through LiteLLM after the update returned:

```json
{
  "returned": 1,
  "truncated": false
}
```

The actual result contained `revision: 2`, `method: "bm25"` and the new text. Only the summary fields of the response are shown above.

Additionally, the Python client retrieved both revisions and confirmed the `active: 1` and `active: 0` flags.

The workflow confirms operation of one server using a database shared with an indexing process. It does not replace a load test with multiple concurrent writers and readers.

Full procedure with file contents and commands: [Deployment — Updating documentation while the server is running](DEPLOYMENT.md#7-updating-documentation-while-the-server-is-running).

## 8. Backup and database integrity

The automated tests checked:

- existence of database schema version `1`;
- FTS5 index integrity using its `integrity-check` command;
- finding content after FTS5 rebuilding;
- matching statistics between the source database and its backup.

Backup and index rebuilding were also performed during real-world CLI testing. Section 3.5 presents an independent example reproducible without additional services.

It is worth checking not only statistics but also retrieval of representative document contents from the backup.

Example additional check of the test backup from section 3:

```bash
MDOCS_DB_PATH="$TEST_DIR/backup.sqlite3" \
  uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- servicemarkerbeta
```

In the additional check, the backup returned the same document, `doc_id = 3`, `revision: 2` and contents with the term `servicemarkerbeta`, matching the source database state at backup time.

If the SQLite client is available, a read-only database integrity check can be performed:

```bash
sqlite3 -readonly "$TEST_DIR/backup.sqlite3" 'PRAGMA integrity_check;'
```

Expected result for a consistent database:

```text
ok
```

For the prepared backup, the `PRAGMA integrity_check` result was additionally confirmed using Python's `sqlite3` module in read-only mode. The result was `ok`.

Do not confuse this check with FTS5 index integrity checking. On a separate copy, the procedures described in [Database](DATABASE.md#9-index-rebuilding-and-consistency-checks) can be used.

Comparing a few statistics does not fully establish equivalence of both databases, and FTS5 rebuilding does not repair arbitrary SQLite corruption.

## 9. Security and error handling checks

| Negative case | Expected behavior | Confirmation |
| --- | --- | --- |
| ZIP with a `../escape.txt` entry | Reject prohibited path | Automated |
| Invalid Sphinx Inventory format | Inventory reading error | Automated |
| Inventory decompression limit exceeded | Reject data | Automated |
| Address outside permitted web documentation scope | Prohibited page is not indexed | Automated |
| Scan failure during local `--sync` | Previously stored documents are not deactivated because of an incomplete scan | Automated |
| `search_docs` with `limit = 999` | Tool error response | Automated |
| `get_document` with nonexistent ID | `isError: true` | Automated and real-world |
| Unapproved `embedding_endpoint` | Reject override | Automated and real-world |
| Unavailable model services | Search using available method | Automated and real-world |
| Data directory with incorrect UID/GID | Write error; successful initialization after preparing proper ownership | Real-world |
| Invalid gateway client key | Gateway authentication rejected | Real-world |

The embedding address override rejection test concerns an explicit MCP tool argument. It is not a full SSRF, HTTP client security or key management audit.

`mdocs 0.1.0` does not provide built-in HTTP client authentication or separate access control for each namespace. Where authorization is required, an appropriate external layer must provide it. These tests do not attest to the security of a server exposed directly to the Internet.

Example messages and diagnostic methods are described in [Troubleshooting](TROUBLESHOOTING.md).

## 10. CI and release tests

The repository includes an example Gitea Actions configuration for automated checks in `.gitea/workflows/ci.yml`. It defines two jobs: application tests and container image build with a control run.

```mermaid
flowchart LR
    A["Push or<br/>pull request"] --> B["Job: tests"]
    A --> C["Job: container"]
    B --> D["uv sync --locked<br/>ruff + pytest"]
    D --> E["uv build"]
    C --> F["Podman / Docker<br/>build"]
    F --> G["mdocs --version"]
```

The prepared configuration runs the two jobs independently. The diagram does not mean the second branch waits for the first to finish or that the image is automatically published.

### 10.1. Checks performed during release preparation

| Check | Result recorded on December 24, 2026 |
| --- | --- |
| `uv lock --offline` | 60 packages resolved |
| `uv sync --locked --offline` | Succeeded after dependencies had been downloaded |
| `uv run --locked mdocs --help` | Commands displayed correctly |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked pytest -q` | 14 passed, 1 warning |
| `uv build --offline` | sdist and wheel packages created |

`pytest` and `ruff` were repeated while preparing this document, with results consistent with the initial check. Package building was not repeated at this stage.

### 10.2. Building the image

Building the base container image from the supplied `Containerfile` and running it were verified in a real rootless Podman environment:

```bash
podman build -f Containerfile -t localhost/mdocs:0.1.0 .
podman run --rm localhost/mdocs:0.1.0 --version
```

Expected result:

```text
0.1.0
```

Displaying the version alone demonstrates only that the application can start inside the image. Further testing should include initialization, indexing, searching and an MCP session as described in [Deployment](DEPLOYMENT.md).

An image variant with diagnostic tools was also prepared and used during manual testing. The intended `Containerfile-tools` provides a separate practical image variant rather than an additional application requirement.

Execution of the entire Gitea Actions configuration on an actual runner or publication of artifacts to a registry has not been confirmed. The CI configuration is available for use in your own environment.

## 11. Areas not yet verified

Tests to date cover the basic and advanced functions of the application, but should not be used to draw conclusions about scalability or security of the entire deployment.

| Area | Further checks |
| --- | --- |
| Performance | Compare indexing time, memory and search latency for different collection sizes |
| Concurrency | Multiple clients and writer processes, long-lived connection test |
| Crash resilience | Host reboot, service recovery, process interruption during writes and restoration from backup in a separate environment |
| Model compatibility | Different embedding services and rerankers, request size limits |
| Client compatibility | Other versions of MCP SDK, ToolHive, LiteLLM and Open WebUI, other MCP applications |
| Extraction | Scanned PDF requiring OCR, complex tables, unusual documents and encodings |
| Security | Expanded negative tests for transport, archives, limits, access and network isolation |
| CI | Pipeline execution on the intended runner and in additional environments |
| Runtime | Other Linux distributions, user mappings, Docker and other CPU architectures |

There is also no measured code coverage percentage, independent security audit or formal search-quality benchmark. Real-world tests should not be interpreted as a guarantee of support for arbitrary documents or model services.

### 11.1. Checklist for the next release

When preparing a new application version, it is worth repeating at least:

- [ ] Static code checks and the entire current automated test suite.
- [ ] Build packages and the container image.
- [ ] Initialize a new database and test the full document lifecycle.
- [ ] Index an existing database created by the previous version and check schema compatibility.
- [ ] Index sample web and Sphinx documentation, archives and binary files.
- [ ] Keyword search, hybrid search, reranking and controlled service unavailability tests.
- [ ] Document pagination and historical revision checks.
- [ ] STDIO and Streamable HTTP connections with an MCP client.
- [ ] Connections through ToolHive, LiteLLM and Open WebUI, if the scenario applies to the release.
- [ ] Update documentation while the server is running.
- [ ] Create a backup, test restoration and check contents from the backup.
- [ ] Review known limitations and update both language versions of the documentation.

If an external service is unavailable, record that the relevant test could not be performed rather than marking it as passed on the basis of successful HTTP fixture tests.

## Further information

- [Tutorial](TUTORIAL.md) — practical examples and functional tests.
- [CLI Reference](CLI-REFERENCE.md) — command syntax, options and exit codes.
- [Configuration](CONFIGURATION.md) — settings and parameter ranges.
- [Architecture](ARCHITECTURE.md) — how application features work.
- [Database](DATABASE.md) — schema, revisions and backups.
- [MCP Reference](MCP-REFERENCE.md) — tools, data formats and transports.
- [Deployment](DEPLOYMENT.md) — deployment and integration scenarios.
- [Troubleshooting](TROUBLESHOOTING.md) — diagnosing failure paths.
- [Roadmap](ROADMAP.md) — known limitations and planned extensions.

[Back to README](../README.md)
