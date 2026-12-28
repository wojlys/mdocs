[Back to README](../README.md)

# Deployment — mdocs 0.1.0

This document presents three tested deployment scenarios for `mdocs`: a standalone MCP server, direct integration with Open WebUI, and a ToolHive-managed deployment with a LiteLLM gateway. All three use the same container image and data structure.

You do not need an AI model, Apache Tika or an external vector database to start a basic MCP server and search text documents.

## Table of contents

- [1. Choosing a deployment scenario](#1-choosing-a-deployment-scenario)
- [2. Preparing the environment](#2-preparing-the-environment)
- [3. Scenario 1 — standalone MCP server](#3-scenario-1--standalone-mcp-server)
- [4. Scenario 2 — Open WebUI integration](#4-scenario-2--open-webui-integration)
- [5. Scenario 3 — ToolHive and LiteLLM](#5-scenario-3--toolhive-and-litellm)
- [6. Optional semantic search and reranking](#6-optional-semantic-search-and-reranking)
- [7. Updating documentation while the server is running](#7-updating-documentation-while-the-server-is-running)
- [8. Summary and further information](#8-summary-and-further-information)

## 1. Choosing a deployment scenario

| Scenario | Additional components | Transport | Use case |
| --- | --- | --- | --- |
| Standalone MCP server | Python client or MCP Inspector | Streamable HTTP | Initial setup, diagnostics, custom applications |
| Open WebUI integration | Open WebUI and a model supporting tool calls | Streamable HTTP | Using documentation in conversations with a model |
| ToolHive and LiteLLM | ToolHive, LiteLLM, MCP client | STDIO, then Streamable HTTP through the ToolHive proxy | MCP server management and centralized access through an AI gateway |

```mermaid
flowchart LR
    A["Custom client<br/>or Inspector"] -->|HTTP| D["mdocs<br/>standalone"]
    B["Open WebUI<br/>+ LLM"] -->|HTTP| D
    C["AI client"] --> E["LiteLLM"]
    E -->|HTTP| F["ToolHive"]
    F -->|STDIO| G["mdocs"]
    D --> H[("SQLite")]
    G --> I[("SQLite")]
```

The two instances of `mdocs` in the diagram represent alternative deployment options. There is no need to run both. Each instance can use its own data directory; sharing a directory is an explicit administrative decision.

All scenarios can be extended with binary document extraction through Apache Tika, embeddings or reranking. The following examples do not require all services to be running at the same time.

### 1.1. Test environment

The examples were verified in a Linux environment with rootless Podman, two hosts on a private network, and working optional services.

| Component | Role in the tests |
| --- | --- |
| Host A | Podman, `mdocs:0.1.0` image, optionally ToolHive |
| Host B | Open WebUI, access to a language model, optionally LiteLLM and Apache Tika |
| `127.0.0.1:8080` | Initial local test on host A |
| `192.168.0.3:18088` | Example direct MCP server address for Open WebUI |
| `192.168.0.3:18087` | Example ToolHive proxy address |

The tests used ToolHive `0.80.0`, LiteLLM `1.115.0` and Apache Tika Server `3.4.0`. Administrative interfaces and external tool options may differ in other versions. The two private addresses shown are independent examples, not addressing requirements.

> **Important:** direct HTTP in `mdocs 0.1.0` does not provide client authentication. The local example uses a loopback address, and the cross-host examples use a trusted test environment. A private IP address is not an authorization mechanism. Do not expose an unsecured server publicly. Routing, firewall, reverse proxy, authentication and encryption configuration for client access are outside the scope of this document.

## 2. Preparing the environment

Perform the following steps once. If you already have a container image and a prepared data directory, proceed to your chosen scenario.

The examples use Bash and rootless Podman. Run the commands as the user who will manage the containers. Running the server itself does not require system administrator privileges.

### 2.1. Building the image

From the repository root:

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.0

podman build -f Containerfile -t "$MDOCS_IMAGE" .

podman run --rm --network none "$MDOCS_IMAGE" --version
```

Expected output:

```text
0.1.0
```

The program runs inside the container as the `mdocs` user with UID and GID `10001`. The default entrypoint is `mdocs`, so program commands such as `config init` or `serve` follow the image name directly.

The repository also provides a diagnostic variant, `Containerfile-tools`, which includes tools such as `curl`, `jq`, `sqlite3` and `strace` while retaining the same entrypoint:

```bash
export MDOCS_TOOLS_IMAGE=localhost/mdocs-tools:0.1.0
podman build -f Containerfile-tools -t "$MDOCS_TOOLS_IMAGE" .
```

This variant is optional. Do not install diagnostic tools in a running container just to execute regular MCP queries.

### 2.2. Directories and permissions

Prepare a persistent directory for the database and configuration, and a separate directory for documents to be indexed:

```bash
export DATA_DIR="$HOME/mdocs/data"
export DOCS_DIR="$HOME/mdocs/docs"

mkdir -p "$DATA_DIR" "$DOCS_DIR"
podman unshare chown 10001:10001 "$DATA_DIR"
```

With the default rootless Podman mapping, the host user appears as UID `0` inside the container, while the application runs with UID `10001`. A directory created by the host user with permissions `755` is therefore not automatically writable by the application. The `podman unshare chown` command sets the appropriate ownership in Podman's user namespace.

Check the result:

```bash
podman unshare stat -c '%n | UID=%u GID=%g | permissions=%a' "$DATA_DIR"
```

Example output:

```text
/home/user/mdocs/data | UID=10001 GID=10001 | permissions=755
```

Keep the document directory readable by the container. Do not change ownership of the entire home directory or use permissions `777` to resolve write-access issues.

| Mechanism | Purpose |
| --- | --- |
| `podman unshare chown` | Set file ownership under the default rootless Podman UID/GID mapping |
| `:z` | Shared SELinux context for a directory mounted in more than one container |
| `:ro` | Mount source documents read-only |

On systems without active SELinux, the `:z` option can be omitted. It does not replace filesystem permissions. For deployments using a different runtime or UID/GID mapping, prepare the directory according to that runtime's mapping.

### 2.3. Initializing configuration and database

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" config init

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db init
```

Expected paths:

```text
/data/config.toml
/data/mdocs.sqlite3
```

`config init` creates a sample configuration without overwriting an existing file. `db init` creates the SQLite database schema if it does not already exist.

The configuration file can be edited from the host within Podman's user namespace:

```bash
podman unshare vi "$DATA_DIR/config.toml"
```

For the basic scenario, leave `semantic = false` and `rerank = false`. There is no need to configure the sample model service or Tika addresses until you use them. Set your own addresses before enabling these features.

### 2.4. First document

```bash
cat > "$DOCS_DIR/network.md" <<'DOC'
# Network documentation

## Firewall

The firewall controls traffic between network zones.

## DNS

DNS translates domain names into IP addresses.

## VPN

A VPN provides secure communication between remote networks.
DOC

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs --source networking --version 1.0
```

- `--source networking` assigns the document to the `networking` namespace.
- `--version 1.0` assigns an additional text filter, such as a particular documentation version.
- `--network none` prevents network connections. Local Markdown indexing does not require networking.

Response:

```json
{
  "source": "networking",
  "version": "1.0",
  "added": 1,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db stats
```

```json
{
  "active_documents": 1,
  "revisions": 1,
  "chunks": 4,
  "embeddings": 0
}
```

One document and four chunks corresponding to the Markdown headings were created. The absence of embeddings is not an error: basic search uses SQLite FTS5 and BM25.

## 3. Scenario 1 — standalone MCP server

The simplest option requires neither an MCP gateway nor an LLM. After building the image, start the server and test it with any compatible client.

```mermaid
flowchart LR
    A["Python client<br/>or MCP Inspector"] -->|"HTTP /mcp"| B["mdocs<br/>Streamable HTTP"]
    B --> C[("SQLite")]
```

### 3.1. Starting the server

In the first terminal:

```bash
podman run --rm \
  --name mdocs-standalone \
  -p 127.0.0.1:8080:8080 \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" \
  serve --transport streamable-http \
  --host 0.0.0.0 \
  --port 8080
```

| Parameter | Meaning |
| --- | --- |
| `--name mdocs-standalone` | Container name |
| `-p 127.0.0.1:8080:8080` | Publish container port `8080` on the host's local interface |
| `serve` | Start the MCP server |
| `--transport streamable-http` | HTTP-based MCP transport |
| `--host 0.0.0.0` | Listening address inside the container's network namespace |
| `--port 8080` | Application listening port inside the container |

Do not confuse the address inside the container with the address published on the host. In this example the server listens on all interfaces inside the container, but the host port is published only on `127.0.0.1`.

The server is available at:

```text
http://127.0.0.1:8080/mcp
```

Leave the first terminal open. Use a second terminal or MCP Inspector for testing. Stopping the process, for example with `Ctrl+C`, stops the service; the database remains in the host directory.

### 3.2. Python diagnostic client

The repository includes an example program, [`mcp_client.py`](../examples/mcp_client.py), based on the official MCP SDK. It initializes the connection, discovers tools, and allows interactive tool calls. It does not require an LLM, interpret results or modify database contents.

From the repository directory, with `uv` installed:

```bash
uv sync
uv run python examples/mcp_client.py
```

There are several ways to specify the address:

```bash
uv run python examples/mcp_client.py 127.0.0.1 8080
uv run python examples/mcp_client.py 127.0.0.1:8080
uv run python examples/mcp_client.py http://127.0.0.1:8080/mcp
```

When only the host address is provided, the default port is `8080`. The client also supports DNS names and IPv6 addresses. A full URL can specify a different HTTP(S) endpoint. The demonstration client does not implement additional HTTP authentication or an option to supply a custom CA.

| Argument | Meaning |
| --- | --- |
| `address` | IP address, hostname, `host:port` or full URL |
| `port` | Optional separate port argument |
| `--source` | Initial namespace |
| `--version` | Initial version filter |
| `--mode` | `auto`, `keyword` or `hybrid` (default: `auto`) |
| `--limit` | Result count, `1–100` (default: `5`) |
| `--timeout` | MCP response timeout in seconds (default: `60`) |
| `--query` | Execute a single search and exit |
| `--help` | Display client help |

An excerpt from an actual session using the document from section 2:

```text
Connecting to http://127.0.0.1:8080/mcp
Connected to mdocs. Available tools: search_docs, get_document, list_sources, document_history

Namespaces:
  networking | version: 1.0 | documents: 1

Query> firewall

Found 1 returned result(s).

[1] Network documentation
    Source: networking | Version: 1.0
    Document ID: 1 | Revision: 1 | Chunk: 1 (ID 2)
    Heading: Network documentation / Firewall
    URI: file:///docs/network.md
    Method: bm25 | Score: 1.402232927

## [Firewall]

The [firewall] controls traffic between network zones.
```

The result contains a `snippet`, an excerpt from a matching chunk. Square brackets mark matched terms in a BM25 result. The `score` is a ranking value, not a probability that the answer is correct.

**Interactive commands**

| Command | Action |
| --- | --- |
| `/sources` | List namespaces, versions and document counts |
| `/source networking` | Restrict searches to `networking` |
| `/source *` | Clear the namespace filter |
| `/version 1.0` | Set the additional version filter |
| `/version ""` | Search documents with an empty version label |
| `/version *` | Clear the version filter |
| `/mode keyword` | Enable full-text search |
| `/mode hybrid` | Explicitly attempt hybrid search |
| `/mode auto` | Use the server configuration |
| `/limit 3` | Change the maximum result count |
| `/get 1` | Read the document with ID `1` |
| `/get 1 1` | Start at the chunk with `ordinal=1` |
| `/get 1 1 100` | Start at character `100` of that chunk |
| `/history 1` | Show revision history |
| `/history 1 20` | Continue history from position `20`, if another page exists |
| `/help` | Display help |
| `/quit` | Exit |

Other input is treated as a search query, except for unrecognized commands starting with `/`. Filters remain active until changed or until the program exits. When a `get_document` response is limited by the response budget, the client explains how to continue using `next_offset` and `next_char_offset`.

Non-interactive mode, useful for simple tests:

```bash
uv run python examples/mcp_client.py 127.0.0.1:8080 \
  --source networking --version 1.0 --mode keyword --limit 3 \
  --query "firewall"
```

### 3.3. MCP Inspector — alternative client

If you prefer a graphical interface, use [MCP Inspector](https://github.com/modelcontextprotocol/inspector). It is an independent tool for checking MCP connections, schemas and responses. Running it through `npx` requires Node.js and npm.

```bash
npx -y @modelcontextprotocol/inspector
```

Open the local address displayed by Inspector (including its session token if required), select **Streamable HTTP** and enter `http://127.0.0.1:8080/mcp`. Connect and navigate to the tools view.

Select `search_docs` and provide, for example:

```json
{
  "query": "firewall",
  "source": "networking",
  "version": "1.0",
  "mode": "keyword",
  "limit": 3
}
```

A successful result contains at least one match from the prepared document. See the [MCP Reference](MCP-REFERENCE.md) for a detailed description of the four tools and their parameters.

## 4. Scenario 2 — Open WebUI integration

Open WebUI supports a direct connection to an MCP Streamable HTTP server. The language model can use the tools provided by `mdocs` without connecting the server through ToolHive or LiteLLM.

```mermaid
flowchart LR
    A["User"] --> B["Open WebUI"]
    B <-->|"Tool calls"| C["Language model"]
    B -->|"HTTP /mcp"| D["mdocs"]
    D --> E[("SQLite")]
```

This section uses the existing environment from section 2 and extends it with a larger documentation collection. A working Open WebUI instance and a language model supporting tool calls are required.

### 4.1. Indexing VyOS documentation

The example uses the publicly available [VyOS documentation](https://docs.vyos.io/en/rolling/) in PDF format. The test used the `rolling` documentation dated October 15, 2026, containing 2,561 pages. You can use another edition or your own PDF document.

Save the downloaded document as `$DOCS_DIR/vyos.pdf`. Prepare a working Apache Tika service. Instructions for optionally running it locally are provided in the [tutorial: PDF and Office via Apache Tika](TUTORIAL.md#7-pdf-and-office-via-apache-tika).

```bash
export MDOCS_TIKA_URL="http://tika.example.invalid:9998/tika"
# Replace the example address with the actual service URL.

podman run --rm \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/vyos.pdf \
  --source vyos \
  --version rolling \
  --kind auto \
  --extract-endpoint "$MDOCS_TIKA_URL"
```

Unlike Markdown indexing, this example does not use `--network none`: the application sends the file to Tika, receives text, splits it into chunks and stores it in SQLite. The running MCP server process is not involved in extraction.

The `--kind auto` parameter identifies the format based on the source, while `--extract-endpoint` specifies the full extraction service URL. Alternatively, configure `tika_url` in TOML and omit this option.

The value `rolling` is an example of a non-numeric `version` filter.

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db stats
```

Actual output for two documents — the Markdown document from section 2 and the PDF:

```json
{
  "active_documents": 2,
  "revisions": 2,
  "chunks": 1463,
  "embeddings": 0
}
```

The VyOS documentation produced `1459` chunks. The number of chunks does not necessarily match the number of pages; it depends on the extracted text and chunking settings. Another PDF edition may produce a different count.

### 4.2. Making the server available to a network client

If Open WebUI runs on a different host or in a separate container, that client's `127.0.0.1` does not refer to the MCP server on host A.

This example uses `192.168.0.3:18088`. Adjust it for your environment.

Stop the previous standalone instance. Edit the configuration:

```bash
podman unshare vi "$DATA_DIR/config.toml"
```

In the main TOML section, add or change the following parameter (before any `[[sources]]` sections):

```toml
http_allowed_hosts = ["192.168.0.3:18088"]
```

This is a list of allowed HTTP `Host` header values, used by the DNS rebinding protection mechanism. It is not a list of client IP addresses or an authorization mechanism. When using a DNS name, specify the appropriate hostname and port instead of the IP address, or add it to the list according to the actual address used by the client.

Restart the server with the new port mapping:

```bash
podman run --rm \
  --name mdocs-standalone \
  -p 192.168.0.3:18088:8080 \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" \
  serve --transport streamable-http --host 0.0.0.0 --port 8080
```

In a second terminal:

```bash
uv run python examples/mcp_client.py 192.168.0.3:18088
```

Interactive commands:

```text
/source vyos
/version rolling
/mode keyword
/limit 3
wireguard
```

The test returned three chunks from the VyOS documentation. The highest-ranked passage came from the WireGuard interface command reference, where the term occurred repeatedly. BM25 ranks word matches, but the highest-ranked passage does not always contain the entire configuration procedure. The client can repeat the search with a more specific query or retrieve more complete passages through `get_document`.

### 4.3. Adding the MCP server

In Open WebUI, logged in as an administrator:

1. Open **Settings → Integrations**.
2. Under **Tools → Connectors**, select the `+` button and the **MCP Streamable HTTP** type.
3. Set the name to `mdocs` and the `Connection ID` to `mdocs`.
4. In the URL field, enter `http://192.168.0.3:18088/mcp`. In the trusted test environment without an additional authentication layer, select `Auth: None`.
5. Use the connection verification button.
6. The message `Connection successful` should appear. Save the configuration using **Save**.

![Adding a direct MCP connection in Open WebUI](images/deployment/openwebui-connection.webp)

*Figure 1. Adding and verifying the connection. The numbers in the screenshot correspond to the steps above.*

The connection must be reachable from where Open WebUI runs. If verification fails, check the address, port, network connectivity and `http_allowed_hosts`. Interface details may change between releases; see the [official Open WebUI instructions](https://docs.openwebui.com/features/tools/mcp/).

### 4.4. Enabling tools and testing with a model

Start a new conversation with a model that supports tool calls. Select `+` → **Tools**, then enable `mdocs`. Disable other documentation connections for the test so that the source of the response can be identified unambiguously.

Example prompt:

```text
Using the indexed VyOS documentation, explain how to
configure a WireGuard site-to-site VPN.

Find the relevant documentation in the vyos namespace.
Provide the required configuration commands and cite
the document ID and relevant chunk ordinals.

Use only information retrieved from the MCP server.
```

![Enabling the mdocs tool in an Open WebUI conversation](images/deployment/openwebui-tools.webp)

*Figure 2. (1) User query, (2) additional features menu, (3) enabling the `mdocs` tool.*

In the test, the model called `search_docs` with the filter `source = "vyos"`, then used `get_document` twice to retrieve additional passages. It produced an answer about key generation, interface configuration and peer parameters, citing the document ID and chunk ordinals.

![Multiple MCP tool calls and the model's answer](images/deployment/openwebui-result.webp)

*Figure 3. Expanded tool call trace and the model's answer based on VyOS documentation.*

This test was performed without embeddings or a reranking model. It demonstrates that a client with an LLM can combine local BM25 search with additional passage retrieval, even for a document spanning more than two thousand pages.

A successful MCP call does not automatically mean that the model produced a complete or correct network configuration. The server provides source data; tool selection, the number of tool calls and the final answer are controlled by the client and the model. Before applying generated commands, verify them against the appropriate documentation version.

## 5. Scenario 3 — ToolHive and LiteLLM

In a larger environment, MCP server management can be delegated to ToolHive and the service registered with LiteLLM. The client then uses the MCP gateway rather than managing a separate connection to every server.

```mermaid
flowchart LR
    A["MCP client<br/>or REST"] --> B["LiteLLM"]
    B -->|"Streamable HTTP"| C["ToolHive<br/>proxy"]
    C -->|"STDIO"| D["mdocs"]
    D --> E[("SQLite")]
```

This scenario assumes a working ToolHive installation configured to use the same Podman runtime in which the image was built. It also assumes a working LiteLLM instance that supports MCP server registration. Installing these services is not part of `mdocs`. See the [ToolHive](https://docs.stacklok.com/toolhive/) and [LiteLLM](https://docs.litellm.ai/) documentation.

### 5.1. Starting the server through ToolHive

Prepare the data directory as described in section 2. If it is being used by a standalone server and you are migrating to ToolHive, stop the previous instance. A separate data directory prepared in the same way can be used for an independent test.

Example of a basic server using only local search:

```bash
thv run \
  --name mdocs \
  --transport stdio \
  --proxy-mode streamable-http \
  --host 192.168.0.3 \
  --proxy-port 18087 \
  --isolate-network=true \
  --permission-profile none \
  --volume "$DATA_DIR:/data" \
  "$MDOCS_IMAGE" -- serve --transport stdio
```

| ToolHive parameter | Meaning |
| --- | --- |
| `--name mdocs` | Name of the managed server |
| `--transport stdio` | Transport between ToolHive and the `mdocs` process |
| `--proxy-mode streamable-http` | Transport exposed by the ToolHive proxy |
| `--host 192.168.0.3` | Proxy listening address on the host |
| `--proxy-port 18087` | Proxy listening port |
| `--isolate-network=true` | Isolation of outbound container traffic in a ToolHive-supported network mode |
| `--permission-profile none` | No permitted outbound connections to network services |
| `--volume` | Mount the persistent data directory at `/data` |

In this scenario the application itself does not listen on an HTTP port. ToolHive communicates with it through the process's standard input and output, while its proxy exposes the HTTP connection.

The `http_host`, `http_port` and `http_allowed_hosts` options in `mdocs` do not configure the ToolHive proxy address in STDIO mode. The proxy address and port are specified through `thv run`.

The data directory was previously prepared using Podman (including the SELinux context where required). In the tested ToolHive version, the `--volume` option does not accept the `:z` flag in the same way as `podman run`.

Check the status:

```bash
thv list
thv logs mdocs
```

If necessary, check the actual listening address on the host:

```bash
ss -ltn | grep ':18087'
```

In the tested configuration, `thv list` displayed a loopback URL even though the proxy listened on the selected interface. In such cases, use the actual proxy address reachable by the client.

Test independently of LiteLLM:

```bash
uv run python examples/mcp_client.py 192.168.0.3:18087
```

### 5.2. Registering the server with LiteLLM

In the LiteLLM administration panel, open **MCP Servers** → **Add New MCP Server**.

| Field | Example value |
| --- | --- |
| MCP Server Name | `mdocs` |
| Alias | `mdocs` |
| Description | `Multipurpose Documentation Service` |
| Transport Type | Streamable HTTP |
| MCP Server URL | `http://192.168.0.3:18087/mcp` |
| Authentication | None (for this trusted test connection only) |

Save the server and assign allowed tools and client permissions according to your LiteLLM configuration. The `Allow All LiteLLM Keys` option simplifies testing in an isolated environment, but exposes the server to all keys of that gateway. It is not required: in a multi-user environment, grant access only to the appropriate keys or groups.

After saving, four tools should be visible:

- `search_docs`,
- `get_document`,
- `list_sources`,
- `document_history`.

### 5.3. Testing through the LiteLLM REST API

LiteLLM provides an additional REST interface for calling registered MCP tools. This is not the native `/mcp` path of `mdocs`.

Prepare your gateway address and a key with access to the MCP server:

```bash
export LITELLM_URL="https://ai.example.invalid"
# Replace the example domain with the actual gateway address.
read -rsp "LiteLLM API key: " LITELLM_API_KEY
echo
```

Test namespace listing:

```bash
curl -fsS \
  -X POST "$LITELLM_URL/mcp-rest/tools/call" \
  -H "Authorization: Bearer $LITELLM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "server_id": "mdocs",
    "name": "list_sources",
    "arguments": {}
  }' | jq .structuredContent
```

Search:

```bash
curl -fsS \
  -X POST "$LITELLM_URL/mcp-rest/tools/call" \
  -H "Authorization: Bearer $LITELLM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "server_id": "mdocs",
    "name": "search_docs",
    "arguments": {
      "query": "firewall",
      "source": "networking",
      "version": "1.0",
      "mode": "keyword",
      "limit": 3
    }
  }' | jq .
```

If the gateway uses a private CA, add `--cacert /path/to/ca-bundle.crt` to `curl`. Do not disable TLS verification. After testing, the variable can be cleared with `unset LITELLM_API_KEY`.

In the LiteLLM response, check `isError: false`, `structuredContent.results` and `method: "bm25"`. The `server_id` value corresponds to the registered server's name in the tested LiteLLM version. Using a `doc_id` from the result, you can similarly call `get_document` and `document_history`. All four operations succeeded in the integration tests.

HTTP status `401` when calling the REST API may indicate a problem with the LiteLLM client key, independently of the `mdocs` configuration. When diagnosing it, omit the `-f` option to see the HTTP response body, and check `list_sources` first, as it does not use model services. Also check whether an invisible control character was introduced while copying the key.

## 6. Optional semantic search and reranking

This is an extension of each scenario, not a separate deployment method. You can use an AI gateway (such as LiteLLM) or direct model service endpoints.

| Feature | Required service |
| --- | --- |
| Embedding | OpenAI Embeddings API-compatible endpoint |
| Reranking | Cohere Rerank API-compatible endpoint |

The tests used `Qwen3-Embedding-0.6b` (1,024 dimensions in the test response) and `Qwen3-Reranker-4b`. Neither is mandatory. Specify the actual model names exposed by your chosen service, including letter case.

### 6.1. Configuration and embedding generation

Edit the existing file:

```bash
podman unshare vi "$DATA_DIR/config.toml"
```

Example settings (replace existing values rather than creating duplicate TOML keys):

```toml
semantic = true
embedding_url = "https://ai.example.invalid/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"

rerank = true
rerank_url = "https://ai.example.invalid/rerank"
rerank_model = "Qwen3-Reranker-4b"
```

If the endpoints require a key, the application supports the shared `api_key` parameter or the `MDOCS_API_KEY` environment variable. This is the key for accessing embedding and reranking services, not an MCP client key. If the key is stored in TOML, protect the file from being read by other users and do not commit it to the repository.

```bash
podman unshare chmod 600 "$DATA_DIR/config.toml"
```

For a private CA, a certificate bundle can be copied into the data directory:

```bash
podman unshare install -m 0644 "$HOME/ca-bundle.crt" \
  "$DATA_DIR/ca-bundle.crt"
```

Then set in TOML:

```toml
ca_bundle = "/data/ca-bundle.crt"
```

Full TLS configuration, available ways to supply keys and settings precedence are described in [Configuration](CONFIGURATION.md).

Generate missing embeddings for active chunks:

```bash
podman run --rm \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" embed
```

The administrative container needs access to the embedding service, so `--network none` is not used. Setting the model name or `semantic = true` alone does not automatically generate embeddings. You can run `embed` again after updating documentation or use the `--embed` indexing option.

### 6.2. Network access in ToolHive

If you started a standalone server (scenarios 1–2), ensure that it can reach the selected services and restart it with the updated TOML configuration.

In scenario 3, the `none` profile blocks outbound connections to model services. Rather than disabling isolation, you can use a profile allowing connections only to the running model service.

Example file, `mdocs-network.json`:

```json
{
  "network": {
    "outbound": {
      "insecure_allow_all": false,
      "allow_host": ["ai.example.invalid"],
      "allow_port": [443]
    }
  }
}
```

Replace the example hostname with the actual model service host. If services run on different hosts, include all required hosts and ports.

The profile applies to **outbound traffic from the MCP container to model services**, not to client connections to the MCP server. It does not change the MCP transport to HTTPS.

Stop the previous ToolHive instance, remove its saved deployment and recreate it with the new profile:

```bash
thv stop mdocs
thv rm mdocs

thv run \
  --name mdocs \
  --transport stdio \
  --proxy-mode streamable-http \
  --host 192.168.0.3 \
  --proxy-port 18087 \
  --isolate-network=true \
  --permission-profile "$(pwd)/mdocs-network.json" \
  --volume "$DATA_DIR:/data" \
  "$MDOCS_IMAGE" -- serve --transport stdio
```

The command above assumes that the profile was saved in the current directory and that the data directory was mounted as a persistent bind mount. It does not delete the database located in the host directory. Keeping the same name and proxy URL allows the existing LiteLLM registration to be retained.

If you used overrides such as `MDOCS_SEMANTIC=false` or `MDOCS_RERANK=false`, remove them from the new deployment configuration. Environment variables take precedence over their corresponding TOML parameters.

For more information about permitting traffic, see [ToolHive network isolation](https://docs.stacklok.com/toolhive/guides-cli/network-isolation).

### 6.3. Verifying operation

Example test using the diagnostic client, assuming the database contains the Markdown document from section 2:

```bash
uv run python examples/mcp_client.py 192.168.0.3:18087 \
  --source networking --version 1.0 --mode hybrid --limit 3 \
  --query "isolating communication between security zones"
```

For a standalone deployment, use the direct server address instead of the ToolHive address.

| Result method | Interpretation |
| --- | --- |
| `rrf+rerank` | Hybrid search with successful reranking of candidates |
| `rrf` | Hybrid search without final reranking |
| `bm25+rerank` | BM25 candidates reranked successfully, without vector ranking |
| `bm25` | Full-text search |

If the configuration contains `semantic = true` and `rerank = true`, the `auto` mode uses these settings. The `keyword` mode still allows local search without connections to models. When external services are unavailable, the application may return results from the available method; a query based purely on meaning may then return no matches.

The integration tests confirmed `rrf+rerank` both when searching directly inside the container and when using ToolHive and LiteLLM. If a problem occurs, inspect the effective configuration of the running container:

```bash
podman exec mdocs mdocs config show
```

The command refers to a container named `mdocs` (use `mdocs-standalone` for the standalone server). It masks the `api_key` value, but does not confirm that the existing server process has read the latest TOML version. Restart the server after changing settings. A restart is not necessary after ordinary changes to database contents.

## 7. Updating documentation while the server is running

The MCP server exposes read-only tools. Indexing is performed by a separate CLI process, which can use the same data directory while the server is running.

```mermaid
flowchart LR
    A["CLI indexing<br/>administrative container"] -->|"Write"| B[("SQLite /data")]
    B -->|"Read"| C["Running MCP server"]
    C --> D["MCP client"]
```

The following test can be performed in any scenario. Do not stop the server.

### 7.1. Adding a document

```bash
mkdir -p "$DOCS_DIR/live"

cat > "$DOCS_DIR/live/status.md" <<'DOC'
# Live index test

The liveindexprobe service is operational.
Documentation can be updated while the MCP server is running.
DOC

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR/live:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/status.md \
  --source deployment-live-test --version 1.0
```

For a new source, the expected values are `added: 1`, `updated: 0` and `complete: true`.

In the running MCP client, enter:

```text
/source deployment-live-test
/version 1.0
/mode keyword
liveindexprobe
```

Expect one match in the current document. The previously started server does not require a restart to see it.

### 7.2. Changing content

In the administrative session, replace the file's contents:

```bash
cat > "$DOCS_DIR/live/status.md" <<'DOC'
# Live index test

The liveindexprobeupdated service is operational.
This document has been updated without restarting the MCP server.
DOC

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR/live:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/status.md \
  --source deployment-live-test --version 1.0
```

Response:

```json
{
  "source": "deployment-live-test",
  "version": "1.0",
  "added": 0,
  "updated": 1,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

Check in the running client:

```text
Query> liveindexprobe
Found 0 returned result(s).

Query> liveindexprobeupdated
Found 1 returned result(s).
```

In the actual test with a larger database, the first revision's ID was `95` and the new revision's ID was `96`. Reading the history returned:

```text
Query> /history 96

History for document 96:
  ID 96 | revision 2 | active: 1 | fetched: 2026-12-27T19:29:02.291417+00:00
  ID 95 | revision 1 | active: 0 | fetched: 2026-12-27T19:27:58.253518+00:00
```

Use the ID returned by your own database, since identifiers depend on the order in which documents were indexed.

The `/get 96` command returned the current contents with the word `liveindexprobeupdated`, while `/get 95` still returned the previous contents with the word `liveindexprobe` and `active: 0`. Regular search considers only active revisions. Providing a specific ID still allows an inactive revision to be read.

If you use semantic search, after an update generate missing embeddings for the new active chunks using `embed` or the `--embed` indexing option. Generating embeddings does not require a server restart either.

For details about sharing SQLite, revisions, WAL and backups, see [Database](DATABASE.md).

## 8. Summary and further information

| Test stage | Expected confirmation |
| --- | --- |
| Image build | `--version` returns `0.1.0` |
| Initialization | `config.toml` and `mdocs.sqlite3` are created |
| Local indexing | One Markdown document, four chunks |
| Standalone | Client connects and performs BM25 search |
| Open WebUI | Model calls MCP and retrieves documentation content |
| ToolHive / LiteLLM | Four tools available through the gateway |
| Optional models | `rrf+rerank` result with compatible embeddings and available model services |
| Documentation update | New revision visible without restarting MCP |

The practical examples in this document deliberately focus on deployment and communication with the server. Other features are described in:

- [Tutorial](TUTORIAL.md) — indexing different types of documentation and functional tests.
- [CLI Reference](CLI-REFERENCE.md) — administrative commands and options.
- [Configuration](CONFIGURATION.md) — full description of TOML, environment variables and limits.
- [MCP Reference](MCP-REFERENCE.md) — tool schemas and responses.
- [Architecture](ARCHITECTURE.md) — data flow and search implementation.
- [Database](DATABASE.md) — SQLite, history and backups.
- [Troubleshooting](TROUBLESHOOTING.md) — diagnostics and known limitations.

[Back to README](../README.md)
