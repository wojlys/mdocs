[Back to README](../README.md)

# Roadmap — mdocs

This document describes known limitations of `mdocs 0.1.0` and possible directions for further development. It is neither a description of features available in the current version nor a release schedule.

Three tasks relating to external service authorization have been identified for implementation. Other enhancements are proposals for consideration.

## Table of contents

- [1. Principles for further development](#1-principles-for-further-development)
- [2. External service authorization](#2-external-service-authorization)
- [3. Search and result relevance](#3-search-and-result-relevance)
- [4. Document chunking and extraction](#4-document-chunking-and-extraction)
- [5. Source indexing](#5-source-indexing)
- [6. Database management](#6-database-management)
- [7. MCP protocol and clients](#7-mcp-protocol-and-clients)
- [8. Deployment and software quality](#8-deployment-and-software-quality)
- [9. Proposed order of work](#9-proposed-order-of-work)

## 1. Principles for further development

Application development should preserve its fundamental principles:

- a local SQLite database, without requiring a separate database server;
- keyword search without access to AI models;
- optional Apache Tika extraction, semantic search and reranking;
- arbitrary textual values of `source` and `version`, independent of the application's versioning system;
- revision history and the ability to cite document passages;
- administrative operations performed through the CLI, with MCP tools intended for reading;
- the ability to update the index while the MCP server is running.

Enhancements should not force users working exclusively with local documentation to change their deployment method.

## 2. External service authorization

### 2.1. Current state in version 0.1.0

| Service | Configuration URL | API key |
| --- | --- | --- |
| Apache Tika | `tika_url` | No dedicated authorization configuration |
| Embeddings | `embedding_url` | Shared `api_key` or `MDOCS_API_KEY` |
| Reranking | `rerank_url` | Shared `api_key` or `MDOCS_API_KEY` |

A shared key is convenient when both models are available through a single AI gateway, but makes it harder to use services protected by independent keys. The `ca_bundle` parameter concerns trust in TLS certificates rather than service authorization.

### 2.2. Tasks identified for implementation

- [ ] **Apache Tika authorization** — allow configuration of an API key or another agreed authorization mechanism when the extraction service is protected, for example, by an HTTP gateway.
- [ ] **Separate API key for embeddings** — allow authentication credentials to be configured independently of the reranker.
- [ ] **Separate API key for the reranker** — allow authentication credentials to be configured independently of the embedding model.

Intended separation of responsibilities:

```mermaid
flowchart LR
    M["mdocs"] --> T["Apache Tika<br/>Extraction authorization"]
    M --> E["Embedding model<br/>Separate API key"]
    M --> R["Reranker<br/>Separate API key"]
```

This does not require maintaining three physically separate servers. All services can still use a single gateway.

### 2.3. Proposed implementation principles

- Independent authentication credentials for each service, configurable through TOML and corresponding environment variables.
- Retain the ability to operate without API keys and clearly define backward compatibility with the shared `api_key`.
- Clearly define behavior when an environment variable exists but contains an empty value.
- Mask keys in `config show` and do not expose their values in logs, diagnostic messages or MCP responses.
- Associate authentication credentials with the appropriate service and URL. Approving an alternative URL in `allowed_embedding_urls` or `allowed_rerank_urls` should not, by itself, authorize sending it another service's key.

Implementation checks should cover successful calls to all three services, missing authorization, incorrect keys and the use of alternative URLs.

Details of current settings: [Configuration](CONFIGURATION.md).

## 3. Search and result relevance

| Proposal | Current limitation |
| --- | --- |
| Literal search | `keyword` mode splits queries into words; it does not guarantee exact syntax matching |
| Result grouping | Several chunks from one document may occupy a significant part of the results list |
| Relevance threshold | No configurable minimum relevance threshold |
| Independent candidate limits | `candidate_k` is used by both search mechanisms and when combining their results |

### 3.1. Literal search

When searching technical documentation, characters such as `--`, `_`, `.` and `/` are significant. In the current `keyword` mode, a query for `--max-output-tokens` does not require the entire option to appear in that form.

A literal search mode would allow CLI option names, paths, error identifiers and code fragments to be matched while preserving special characters.

Case sensitivity, whitespace handling and the way literal matches are combined with ranking remain to be determined. The new mode should not change the existing behavior of `keyword`, `hybrid` and `auto` modes.

### 3.2. Result grouping and deduplication

In large documents and Sphinx documentation, many matches may relate to the same page, module or adjacent chunks.

Optional grouping of results by document and limiting the number of nearly identical passages are proposed. Original document identifiers, `ordinal`, `source`, `version` and references to the content should remain available.

This mechanism should not be confused with physical deduplication of data across namespaces. An identical document may intentionally be indexed as part of two different documentation collections. Values of `version` remain arbitrary labels rather than numbers used to automatically select the latest version.

### 3.3. Relevance threshold and model limits

Currently, `limit` determines the maximum number of results, not their minimum relevance. Semantic search may also return weakly related passages.

Any relevance threshold should account for the ranking method. `score` values from BM25, RRF and different rerankers are not directly comparable.

Separate candidate limits for BM25, vector search and the reranker are worth considering. In `mdocs 0.1.0`, the candidate count is determined by `max(candidate_k, limit)`, and the combination of both lists is limited to the same count before reranking. The actual number of matches may be lower.

Future configuration should allow the number of passages sent to the reranker to be adjusted to the limits of its API and model, with clear reporting of the effective limit and behavior on service errors.

## 4. Document chunking and extraction

### 4.1. Individual chunking configuration

The `chunk_chars` parameter is currently shared across indexed sources. Markdown documents are split with headings taken into account, but the application does not provide individual settings for size, overlap or section depth for each source.

Proposed enhancements:

- configure chunk size for individual namespaces or source definitions;
- optional overlap between adjacent passages;
- specify a minimum chunk size and depth of headings to consider;
- preserve the integrity of code blocks, lists and tables where the input format permits.

A change to the chunking policy should involve controlled reindexing of selected sources and generation of missing embeddings for newly active chunks. Identifiers and content of retained revisions should not be overwritten.

### 4.2. Structure of binary documents

Apache Tika can extract text from many formats without using an AI model. However, it does not guarantee preservation of the document's original layout.

Possible enhancements include:

- improved recognition of tables, code blocks and section boundaries;
- use of page numbers, spreadsheet sheet names and slide numbers when the extractor provides that information;
- verification of scanned PDF support using optional OCR.

The objective is to obtain passages useful for search and more precise source citations, rather than to reproduce the full appearance of the input file.

## 5. Source indexing

### 5.1. Web and Sphinx documentation scope discovery

Currently, the administrator specifies the indexing starting point and, when needed, permitted paths in `allowed_paths` and crawl limits. Automatic scope suggestions are not available.

A source discovery mode is worth considering. Before indexing, it could present detected URL prefixes, Sphinx Inventory availability, potential documentation scope and reasons for skipping resources. Automatically discovered prefixes should not extend the indexing scope without an administrator's decision.

### 5.2. Controlled synchronization of remote sources

In version `0.1.0`, the `--sync` option can mark missing documents inactive after a complete local source scan. Deletion based on a remote scan is deliberately disabled because the crawler cannot guarantee completeness.

Before extending this function to remote sources, a reliable mechanism for establishing completeness of their contents must be developed. A document missing from a remote server response should not automatically result in deactivation of its last valid revision.

Additional proposals:

- support for `robots.txt` and clear reporting of access restrictions;
- conditional fetching based on HTTP validators, when provided by the server;
- more detailed reporting of skipped URLs, redirects and reasons for incomplete scans.

### 5.3. Archives

Nested archives are not expanded automatically. Any support for multi-level archives should preserve existing path safeguards and limits on sizes and member counts.

The cumulative extraction scope across all levels must be taken into account. Applying limits separately to each archive alone does not protect against excessive resource consumption.

## 6. Database management

### 6.1. Namespace deletion and history pruning

Revision history is preserved in the database without automatic pruning. There is no dedicated administrative command to delete an entire namespace or limit revision history.

Proposed features:

- delete data within a specified `source` and optionally `version`;
- prune inactive revisions according to an explicit retention policy;
- preview planned changes without executing them (dry-run mode);
- report the numbers of documents, chunks and embeddings affected.

Implementation should preserve the consistency of the FTS5 index, record relationships and vectors. Irreversible deletion operations should require a deliberate administrator decision and be preceded by a backup.

Deletion must be distinguished from deactivating a document with `--sync`, which preserves its history.

### 6.2. Embedding management

The embedding model identifier used in the database currently depends on `embedding_url` and `embedding_model`. Vector dimension compatibility is also checked during search.

A change to a model or its version on the provider's side, without a change to the URL and name configured in the application, may remain undetected. Equal vector dimensions do not guarantee compatibility.

Possible enhancements include:

- explicitly labeling the embedding model generation or version;
- forcing vector recomputation for a selected collection;
- deleting unused generations of embeddings while retaining other data;
- reporting the number of active chunks without vectors for a selected model.

Changing the reranker does not in itself require recomputing stored embeddings, because the reranker evaluates the supplied passages independently of how their vectors were generated.

### 6.3. Scaling vector search

Version `0.1.0` searches vectors in batches, performing a linear scan of matching records in SQLite. The number of comparisons increases with the number of vectors in the search scope.

Before selecting a specialized ANN (Approximate Nearest Neighbour) index, search latency, memory consumption and the impact on relevance should be measured on collections of different sizes.

If measurements justify the change, an ANN index could provide an optional acceleration mechanism. It should not force every deployment to replace SQLite with an external vector database.

Details of the existing data structure: [Database](DATABASE.md).

## 7. MCP protocol and clients

### 7.1. Authentication and namespace access

`mdocs 0.1.0` does not provide built-in HTTP client authentication or permission separation by `source`. The `http_allowed_hosts` and `http_allowed_origins` lists are part of transport protection, but do not identify users.

Possible directions include optional authentication and namespace-level access control. Deployments using an external gateway should retain the ability to manage access at that gateway.

If namespace authorization is introduced, it must cover all tools:

| MCP tool | Scope of access control |
| --- | --- |
| `list_sources` | Visibility of namespaces and versions |
| `search_docs` | Search only permitted sources |
| `get_document` | Read revisions only from permitted sources, including when `doc_id` is known |
| `document_history` | Access history only for authorized documents |

Search filters should not replace permission checks. Indexing and document deletion operations are still not intended to be exposed as MCP tools.

### 7.2. Response limits and pagination

In the current version, `max_output_tokens` limits the size of the compact JSON response measured in UTF-8 bytes. It does not specify the token count of a particular language model.

A clearer parameter name preserving compatibility with the existing API, or optional token counting using a specified tokenizer, could be considered.

The `list_sources`, `document_history` and `get_document` tools support pagination. `search_docs` limits the number of results through `limit` and the response budget, but does not provide a mechanism to retrieve subsequent result pages.

Any search pagination must account for changes to active revisions between requests and preserve the ranking order.

### 7.3. Integration diagnostics

More detailed reporting of the actual search method selected, effective limits, availability of external services and reasons for falling back to an alternative method is worth considering. Messages should not contain API keys or unnecessarily disclose query or document contents.

The example client `examples/mcp_client.py` could provide more detailed descriptions of connection and protocol errors, including errors nested in exception groups.

How a language model performs multi-step tool calls also depends on the MCP client and model configuration. It is not a feature of the `mdocs` server itself.

Details of the current API: [MCP tools](MCP-REFERENCE.md).

## 8. Deployment and software quality

### 8.1. Distribution preparation

Before publishing the repository and subsequent versions, check that:

- defaults, configuration examples and manifests do not refer to the author's private environment; users specify optional service URLs according to their deployment;
- no API keys, personal data or test documents containing private information are included in the distribution;
- images built from `Containerfile` and `Containerfile-tools`, and the environment prepared using `uv sync`, match the documentation;
- both language versions of the documentation describe the same features, defaults and limitations.

### 8.2. Further testing

| Area | Scope of work |
| --- | --- |
| Configuration compatibility | Database and configuration migration from previous releases, and checks of CLI, ENV and TOML precedence |
| Search | Relevance, response times and result tests on collections of different sizes |
| Models | Different services, request limits, incorrect authorization and incompatible embeddings |
| Database | Concurrent reads and writes, recovery after interrupted operations and restoration from backups |
| Indexing | Documents of different formats, large archives, incomplete sources and extraction errors |
| MCP | Client compatibility, invalid requests, transport controls and live index updates |
| Distribution | Run CI pipelines on intended runners and check additional runtime environments |

This list does not imply that all of these scenarios have already been checked. The scope and results of completed tests are described in [Validation](VALIDATION.md).

## 9. Proposed order of work

The following groups are a proposal for organizing further work, not a release schedule.

| Stage | Scope | Completion criterion |
| --- | --- | --- |
| 1 — Distribution | Review configuration and materials published with the application | No private data or dependencies on a particular test environment |
| 2 — Service integration | Tika authorization and separate API keys for embeddings and reranking | Independent service authorization, configuration and error case checks |
| 3 — Search quality | Literal search, result grouping, limits and relevance thresholds | Regression tests and comparison of results on technical documentation |
| 4 — Data lifecycle | Chunking, embedding management, retention and deletion | Database consistency and controlled migration |
| 5 — Enhancements | Web indexing, access control, scaling and diagnostics | Functional tests and measurements justifying the features |

```mermaid
flowchart LR
    A["Distribution<br/>preparation"] --> B["Service<br/>integration"]
    B --> C["Search<br/>quality"]
    B --> D["Data<br/>lifecycle"]
    C --> E["Testing and<br/>enhancement assessment"]
    D --> E
```

Individual tasks can be performed independently if they do not depend on prior changes to the configuration or data structure.

## Further information

- [Architecture](ARCHITECTURE.md) — current application mechanisms.
- [Configuration](CONFIGURATION.md) — available parameters and their values.
- [Database](DATABASE.md) — index structure, revisions and maintenance.
- [Deployment](DEPLOYMENT.md) — verified integration scenarios.
- [Validation](VALIDATION.md) — completed tests and further verification.

[Back to README](../README.md)
