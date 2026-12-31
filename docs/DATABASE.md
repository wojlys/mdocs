[Back to README](../README.md)

# Database — mdocs 0.1.1

SQLite is the central data store of `mdocs`. It stores documentation after text extraction, chunks, the full-text index, embeddings, and revision history.

This document describes the database structure, how to read data using `sqlite3`, and administrative operations such as backup, restoration, and rebuilding the FTS5 index. The examples use Podman containers and database schema version `1`, as used by `mdocs 0.1.1`.

For information about how documents are processed before they are stored in the database, see [Application architecture](ARCHITECTURE.md).

## Table of contents

- [1. Database location and initialization](#1-database-location-and-initialization)
- [2. Accessing the database with SQLite](#2-accessing-the-database-with-sqlite)
- [3. Schema and relationships](#3-schema-and-relationships)
- [4. Application tables](#4-application-tables)
- [5. FTS5 full-text index](#5-fts5-full-text-index)
- [6. Documentation versions and revisions](#6-documentation-versions-and-revisions)
- [7. Example diagnostic queries](#7-example-diagnostic-queries)
- [8. Backup and recovery](#8-backup-and-recovery)
- [9. Index rebuilding and consistency checks](#9-index-rebuilding-and-consistency-checks)
- [10. Concurrency and database size](#10-concurrency-and-database-size)
- [11. Administrative operations in version 0.1.1](#11-administrative-operations-in-version-010)

## 1. Database location and initialization

In the standard container image, the database file is located at `/data/mdocs.sqlite3`. Its location can be changed using the `db_path` setting or the corresponding `MDOCS_DB_PATH` environment variable. The supplied image already sets a default value for `MDOCS_DB_PATH`, so changing only `db_path` in TOML may not be sufficient.

The `/data` directory should reside on persistent storage, available independently of the container's lifecycle. For example, a host directory can be mounted in the container as a bind mount.

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.1
export MDOCS_TOOLS_IMAGE=localhost/mdocs-tools:0.1.1
export DATA_DIR="$HOME/mdocs-tutorial/data"
```

Adjust `DATA_DIR` to the actual location of the existing database. The examples assume a directory prepared according to the [tutorial](TUTORIAL.md#13-test-directories) and the standard database path inside the container.

On systems without active SELinux, the `:z` mount option can be omitted from the examples.

### 1.1. Creating the schema

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db init
```

Example response:

```text
/data/mdocs.sqlite3
```

The command creates the schema of a new database, enables WAL mode, and stores the schema version number. Running it again does not erase existing data. For an existing database, the application checks schema version compatibility; it does not perform automatic migrations.

`config init` only creates the configuration file, not the SQLite tables.

### 1.2. Files in the data directory

The following files may be present while the application is running:

| File | Purpose |
| --- | --- |
| `config.toml` | Application configuration; not part of the SQLite database. |
| `mdocs.sqlite3` | Main database file. |
| `mdocs.sqlite3-wal` | Write-Ahead Log — stores modified database pages, including committed transactions that may not yet be present in the main file. |
| `mdocs.sqlite3-shm` | Shared-memory file used by SQLite to coordinate access and manage the WAL index. |

Example from the local test (sizes in bytes):

```text
   597  config.toml
 53248  mdocs.sqlite3
 32768  mdocs.sqlite3-shm
     0  mdocs.sqlite3-wal
```

Auxiliary files may appear and disappear depending on SQLite activity and open connections. A zero-length WAL does not indicate database corruption. Do not manually remove WAL or SHM files or move the main file of a running database separately.

```mermaid
flowchart LR
    A["Indexing process<br/>transaction writes"] --> B[("mdocs.sqlite3-wal")]
    B -->|Checkpoint SQLite| C[("mdocs.sqlite3")]
    D["CLI / MCP reads"] --> B
    D --> C
    E["mdocs.sqlite3-shm<br/>access coordination"] -.-> A
    E -.-> D
```

A checkpoint is an SQLite operation that transfers committed changes from WAL into the main database file. It is not equivalent to the `mdocs db rebuild` command.

## 2. Accessing the database with SQLite

The commands in this section are intended for **read-only diagnostics**. Use the `mdocs` CLI as the primary tool for database administration.

### 2.1. Access from the diagnostic container

The `mdocs-tools` variant has the same entrypoint as the standard image, but includes additional diagnostic tools such as `sqlite3`, `curl`, `jq`, and `strace`.

```bash
podman run --rm -it --network none \
  -v "$DATA_DIR:/data:z" \
  --entrypoint sqlite3 "$MDOCS_TOOLS_IMAGE" \
  -readonly /data/mdocs.sqlite3
```

- `--entrypoint sqlite3` replaces the default `mdocs` command with the SQLite CLI.
- `-readonly` opens the specified database in read-only mode.
- `-it` enables interactive use.
- The data directory remains mounted in normal read/write mode because SQLite in WAL mode may need access to auxiliary files or may need to create them. The write restriction applies to the `sqlite3` connection, not the entire container.

Alternatively, enter the container shell:

```bash
podman run --rm -it --network none \
  -v "$DATA_DIR:/data:z" \
  --entrypoint /bin/sh "$MDOCS_TOOLS_IMAGE"
```

Then, inside the container:

```bash
ls -la /data
sqlite3 -readonly /data/mdocs.sqlite3
```

If the file cannot be accessed from the host due to rootless Podman user ID mapping, using the same diagnostic image and mount as during indexing avoids changing permissions on existing data.

### 2.2. Reading from the host

If `sqlite3` is installed on the host and you have appropriate permissions for the database files:

```bash
sqlite3 -readonly "$DATA_DIR/mdocs.sqlite3"
```

In the interactive SQLite session:

```text
.databases
.tables
.schema documents
.headers on
.mode column
```

Commands beginning with a dot are SQLite CLI shell commands, not SQL statements. Do not append a semicolon to them. SQL queries are terminated with a semicolon.

Expected set of tables in `mdocs 0.1.1`:

```text
chunks              chunks_fts_data     documents
chunks_fts          chunks_fts_docsize  embeddings
chunks_fts_config   chunks_fts_idx      schema_version
```

If `.tables` returns nothing:

1. Use `.databases` to check the full path of the open database.
2. Make sure that the file is the same one the container sees as `/data/mdocs.sqlite3`.
3. Check the effective configuration using `mdocs config show` and the Podman mount in use.
4. Check whether the database was initialized using `mdocs db init`. Do not initialize an unknown file merely to make tables appear.
5. If the problem occurs only on the host, check the permissions of the directory and WAL/SHM files, and perform the check from the diagnostic container.

The `r/o` indication in the `.databases` output means the connection is read-only. It does not indicate that tables are missing.

To exit the SQLite session, enter `.quit`.

## 3. Schema and relationships

```mermaid
erDiagram
    documents ||--o{ chunks : contains
    chunks ||--o{ embeddings : has
    documents {
        INTEGER id PK
        TEXT source
        TEXT uri
        TEXT title
        TEXT version
        INTEGER revision
        TEXT content_hash
        REAL mtime
        TEXT fetched_at
        INTEGER active
    }
    chunks {
        INTEGER id PK
        INTEGER doc_id FK
        INTEGER ordinal
        TEXT title
        TEXT heading
        TEXT text
    }
    embeddings {
        INTEGER chunk_id PK, FK
        TEXT model_key PK
        INTEGER dim
        BLOB vector
    }
```

Relationships between the main tables:

- A `documents` record corresponds to a specific document revision and may contain multiple chunks in the `chunks` table.
- A chunk may have multiple embeddings in the `embeddings` table, one for each model key.
- Foreign keys link `chunks.doc_id` to `documents.id`, and `embeddings.chunk_id` to `chunks.id`.
- The relationships have an `ON DELETE CASCADE` rule. If a document is physically deleted and foreign key enforcement is enabled for that connection, its chunks and embeddings are deleted as well. `mdocs` enables foreign keys in its connections.

The FTS5 auxiliary tables are not covered by the foreign key relationships shown above. Triggers on the `chunks` table synchronize the index.

### 3.1. Table overview

| Table | Type | Contents |
| --- | --- | --- |
| `documents` | Application | Metadata for individual document revisions. |
| `chunks` | Application | Document text split into fragments. |
| `embeddings` | Application | Chunk vectors associated with the configuration of a particular model. |
| `schema_version` | Application | Database schema version number. |
| `chunks_fts` | Virtual, FTS5 | Full-text index interface. |
| `chunks_fts_data` | Internal FTS5 | Index data, including encoded segments and aggregate information. |
| `chunks_fts_idx` | Internal FTS5 | Structures that help locate index segment data. |
| `chunks_fts_docsize` | Internal FTS5 | Token count information for indexed columns of individual records. |
| `chunks_fts_config` | Internal FTS5 | FTS5 module settings and configuration metadata. |

Internal FTS5 tables should not be modified manually. Their implementation is managed by SQLite.

## 4. Application tables

### 4.1. documents

This table contains one record for each stored document revision. It does not contain the full document text, which resides in the `chunks` table.

| Column | SQLite type | Meaning |
| --- | --- | --- |
| `id` | `INTEGER` | Primary key. Appears as `doc_id` in search responses. |
| `source` | `TEXT` | Namespace, e.g. `homelab`. |
| `uri` | `TEXT` | Document address, e.g. `file:///docs/storage.txt` or a URL with an HTML anchor. |
| `title` | `TEXT` | Title determined during extraction. |
| `version` | `TEXT` | Arbitrary documentation version label. The default is an empty string. |
| `revision` | `INTEGER` | Sequential revision number, starting at `1`, within the same `source`, `uri`, and `version` combination. |
| `content_hash` | `TEXT` | SHA-256 digest of the title, extracted text, and chunking result. |
| `mtime` | `REAL` | Source file modification time as a Unix timestamp in seconds, if available; otherwise `NULL`. |
| `fetched_at` | `TEXT` | Time of the last save or metadata refresh of this revision, in ISO 8601 format (UTC). |
| `active` | `INTEGER` | `1` — active revision; `0` — inactive. |

All columns except `mtime` and the primary key assigned by SQLite have an explicit `NOT NULL` constraint. The primary key is of type `INTEGER PRIMARY KEY`.

The combination `(source, uri, version, revision)` is unique. The partial unique index `docs_active` enforces at most one active revision for a given `(source, uri, version)` combination. After synchronization there may be no active revision.

### 4.2. chunks

This table contains the text of each stored chunk and metadata required for search.

| Column | SQLite type | Meaning |
| --- | --- | --- |
| `id` | `INTEGER` | Chunk primary key, appearing as `chunk_id` in search results. |
| `doc_id` | `INTEGER` | Foreign key to a specific document revision. |
| `ordinal` | `INTEGER` | Chunk order within the revision, starting at `0`. |
| `title` | `TEXT` | Document title, also stored at chunk level for the FTS5 index and embeddings. |
| `heading` | `TEXT` | Heading hierarchy, if recognized. May be an empty string. |
| `text` | `TEXT` | Full chunk text, not just the fragment shown as a `snippet` in search results. |

Each `(doc_id, ordinal)` pair is unique. All columns except the primary key assigned by SQLite have an explicit `NOT NULL` constraint.

`ordinal` is not globally unique, and a chunk's `id` does not specify its position within the document. When retrieving a document using `get_document`, the `offset` parameter specifies the `ordinal` number, not the `chunk_id` value.

This table has no separate `active` column. A chunk's active status is determined by the `documents.active` value of its associated revision.

### 4.3. embeddings

The table stores vectors produced by the embedding service.

| Column | SQLite type | Meaning |
| --- | --- | --- |
| `chunk_id` | `INTEGER` | Chunk identifier. |
| `model_key` | `TEXT` | SHA-256 digest of the full `embedding_url` and `embedding_model` name, separated by a NUL character. |
| `dim` | `INTEGER` | Number of vector dimensions. |
| `vector` | `BLOB` | Normalized vector of `float32` values stored in little-endian order. |

The primary key is composed of `(chunk_id, model_key)`. All columns have a `NOT NULL` constraint. A single chunk may have multiple vectors if different endpoints or model names have been used.

```mermaid
flowchart LR
    A["Chunk<br/>id = 360"] --> B["model_key A<br/>dim = 1024"]
    A --> C["model_key B<br/>dim = 2560"]
    B --> D["BLOB<br/>4096 bytes"]
    C --> E["BLOB<br/>10240 bytes"]
```

The dimensions of the second model in the diagram are illustrative. Each `float32` number occupies 4 bytes, so the vector alone has a size of `dim × 4`. This excludes other columns, indexes, and SQLite overhead.

Neither the model name nor the URL is stored separately in this table. The `model_key` digest alone cannot be used to recover those values. Keeping the configuration used to generate embeddings alongside a database backup is recommended.

Vector search filters stored vectors by `model_key` and the query vector dimension. Vectors from historical revisions remain stored but are not used in ordinary search.

### 4.4. schema_version

| Column | SQLite type | Meaning |
| --- | --- | --- |
| `version` | `INTEGER` | Primary key indicating the database schema version. |

```sql
SELECT version FROM schema_version;
```

In `mdocs 0.1.1`, the result should be `1`. This is the database structure version, not the application version or a documentation version label.

Do not change this value manually to force the application to read a database created by a different version. Changing the number does not migrate the table structure.

## 5. FTS5 full-text index

FTS5 makes it possible to search for words across many documents without the application reading each text fragment individually.

```mermaid
flowchart LR
    A[("chunks<br/>title, heading, text")] -->|INSERT / UPDATE / DELETE| B["SQLite triggers"]
    B --> C[("chunks_fts<br/>full-text index")]
    D["FTS5 query"] --> C
    C --> E["rowid + BM25 ranking"]
    E --> F["JOIN chunks and documents"]
    F --> G["Active revision results"]
```

The virtual table `chunks_fts` indexes the `title`, `heading`, and `text` fields. It uses the existing `chunks` table as its external content source, and its `rowid` corresponds to `chunks.id`.

Table definition:

```sql
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    title, heading, text,
    content='chunks',
    content_rowid='id',
    tokenize='porter unicode61'
);
```

The index contains internal structures required for searching. It is not an independent document or a second table containing a complete copy of the source text.

### 5.1. Automatic index synchronization

| Trigger | Operation on `chunks` | Behavior |
| --- | --- | --- |
| `chunks_ai` | `INSERT` | Adds new field values to the FTS5 index. |
| `chunks_au` | `UPDATE` | Removes previous index data and adds the updated values. |
| `chunks_ad` | `DELETE` | Removes the deleted chunk's data from the index. |

Saving a document, its chunks, and updating FTS5 take place in the same transaction. After successful indexing, there is no need to rebuild FTS5 manually.

Changing `documents.active` does not fire these triggers because it affects a different table. Historical text remains in the FTS5 index, but the application excludes its records through the `active = 1` filter.

### 5.2. Example of direct SQL search

The following query reproduces the basic keyword search method used by `mdocs`, including BM25 weights for the title, heading, and text:

```sql
SELECT c.id AS chunk_id,
       c.doc_id,
       c.ordinal,
       d.title,
       -bm25(chunks_fts, 3.0, 2.0, 1.0) AS score,
       snippet(chunks_fts, 2, '[', ']', ' … ', 40) AS snippet
FROM chunks_fts
JOIN chunks c ON c.id = chunks_fts.rowid
JOIN documents d ON d.id = c.doc_id
WHERE chunks_fts MATCH '"RAIDZ2"'
  AND d.active = 1
  AND d.source = 'homelab'
  AND d.version = '1.0'
ORDER BY score DESC, c.id
LIMIT 3;
```

Direct SQL does not prepare the input query in the same way as the CLI. In this example, we supply valid `MATCH` operator syntax ourselves. The results do not include vector search, RRF, or reranking.

For more information about search methods, see [Application architecture](ARCHITECTURE.md#6-keyword-search).

## 6. Documentation versions and revisions

`version` is an additional text label assigned by the administrator. `revision` is an automatically calculated sequential number for each saved document within that label, namespace, and URI.

Result of the actual test for the `storage.txt` document:

| `id` | `source` | `version` | `revision` | `active` |
| --- | --- | --- | --- | --- |
| `1` | homelab | 1.0 | 1 | 0 |
| `91` | homelab | 1.0 | 2 | 1 |
| `92` | homelab | 2.0 | 1 | 1 |

The identifiers are specific to the test database and may differ in your own database.

```mermaid
flowchart LR
    A["version 1.0<br/>revision 1<br/>active = 1"] -->|Content changes| B["revision 1<br/>active = 0"]
    A -->|Content changes| C["revision 2<br/>active = 1"]
    C -->|File missing during complete local sync| D["revision 2<br/>active = 0"]
    D -->|Identical content returns| C
    D -->|Modified content returns| E["revision 3<br/>active = 1"]
```

- Identical digest of the latest active revision: `unchanged`, without creating another document record.
- Different digest: `updated`, creating the next revision; the previous one remains in the database as inactive.
- New document key: `added`, first revision.
- Document missing during a complete local scan with `--sync`: `removed`, deactivation without physical deletion.
- Rediscovery of the latest inactive revision with an identical digest: `added`, reactivation of the existing record without incrementing the revision number.

All chunks of previous revisions and their previously computed embeddings remain in the database.

An inactive revision is not returned by ordinary search, but its content can still be retrieved using `mdocs get` or the `get_document` MCP tool. The `document_history` tool allows the list of revisions to be retrieved using the identifier of any one of them.

## 7. Example diagnostic queries

Run the following SQL statements in a `sqlite3 -readonly` session. These are independent examples that can be applied to your own database after adjusting the namespace, version, or URI.

### 7.1. Database counters

Standard command:

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db stats
```

Test result after indexing and embedding generation:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

| Counter | What it counts |
| --- | --- |
| `active_documents` | `documents` records with `active = 1`. |
| `revisions` | All `documents` records, including inactive ones. |
| `chunks` | All `chunks` records, including those belonging to inactive revisions. |
| `embeddings` | All stored vectors for all models, including those for inactive revisions. |

SQL equivalent:

```sql
SELECT
    (SELECT COUNT(*) FROM documents WHERE active = 1) AS active_documents,
    (SELECT COUNT(*) FROM documents) AS revisions,
    (SELECT COUNT(*) FROM chunks) AS chunks,
    (SELECT COUNT(*) FROM embeddings) AS embeddings;
```

The test result means that the database contains two inactive revisions (`94 - 92 = 2`). However, the difference between the number of chunks and embeddings cannot establish how many active chunks lack vectors for the current model. Historical revisions and different model keys also affect those counters.

### 7.2. Namespaces and versions

```sql
SELECT source, version,
       COUNT(*) AS all_revisions,
       SUM(active) AS active_documents,
       COUNT(*) - SUM(active) AS inactive_revisions
FROM documents
GROUP BY source, version
ORDER BY source, version;
```

The query also shows `source` and `version` combinations in which no active documents remain. The standard `mdocs sources` command and the `list_sources` MCP tool show groups of active documents.

### 7.3. History of a particular document

```sql
SELECT id, revision, active, fetched_at
FROM documents
WHERE source = 'homelab'
  AND version = '1.0'
  AND uri = 'file:///docs/storage.txt'
ORDER BY revision DESC;
```

Example result showing the identifiers from the test:

```text
id  revision  active
--  --------  ------
91  2         1
1   1         0
```

The `fetched_at` column is omitted from the abbreviated result above. The actual date depends on when the record was indexed or refreshed.

### 7.4. Number and size of document chunks

```sql
SELECT d.id AS doc_id, d.title, d.revision,
       COUNT(c.id) AS chunk_count,
       SUM(LENGTH(c.text)) AS text_chars,
       MAX(LENGTH(c.text)) AS largest_chunk_chars
FROM documents d
JOIN chunks c ON c.doc_id = d.id
WHERE d.active = 1
  AND d.source = 'homelab'
GROUP BY d.id, d.title, d.revision
ORDER BY d.id;
```

The `text_chars` value describes stored fragments, not the original file size or the number of model tokens.

To read the order and content of chunks belonging to a specific revision:

```sql
SELECT id AS chunk_id, ordinal, heading, text
FROM chunks
WHERE doc_id = 91
ORDER BY ordinal;
```

Replace `91` with the identifier of an existing revision.

### 7.5. Embeddings by model key

```sql
SELECT e.model_key, e.dim,
       COUNT(*) AS vectors,
       SUM(d.active) AS active_vectors,
       SUM(LENGTH(e.vector)) AS vector_bytes
FROM embeddings e
JOIN chunks c ON c.id = e.chunk_id
JOIN documents d ON d.id = c.doc_id
GROUP BY e.model_key, e.dim
ORDER BY e.model_key, e.dim;
```

This query shows how many vectors for each key and dimension are present in the database and how many belong to active revisions. It does not indicate whether the same model is still running behind a given key.

### 7.6. Missing embeddings for the current model

First, calculate the model key from the **actual configuration**. This can be done with Python on the host or inside a container. The example uses the tested model name and an illustrative URL:

```bash
python3 - <<'PY'
import hashlib
url = "https://ai.example.org/v1/embeddings"
model = "Qwen3-Embedding-0.6b"
print(hashlib.sha256(f"{url}\0{model}".encode()).hexdigest())
PY
```

Replace the example URL and name with the `embedding_url` and `embedding_model` values obtained from `mdocs config show`. Letter case and the complete URL path matter.

Then insert the resulting key in place of `YOUR_MODEL_KEY`:

```sql
SELECT COUNT(*) AS missing_embeddings
FROM chunks c
JOIN documents d ON d.id = c.doc_id
LEFT JOIN embeddings e ON e.chunk_id = c.id
    AND e.model_key = 'YOUR_MODEL_KEY'
WHERE d.active = 1 AND e.chunk_id IS NULL;
```

A result of `0` means every active chunk has an embedding record for the given key. It does not guarantee that the dimension is correct, the model weights are compatible, or the endpoint is available.

If records are missing, run `mdocs embed` with the correct endpoint, API key, and CA configuration if needed. See [Configuration](CONFIGURATION.md#5-optional-services-tls-and-api-key) for details.

## 8. Backup and recovery

### 8.1. Creating a backup

`mdocs db backup` uses the SQLite Backup API. It creates a consistent copy of the database, including data committed to WAL.

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" \
  db backup /data/mdocs-backup-test.sqlite3
```

The destination file must not exist. The command intentionally does not overwrite previous backups.

```mermaid
flowchart LR
    A[("Running database<br/>SQLite + WAL")] --> B["mdocs db backup<br/>SQLite Backup API"]
    B --> C[("New backup file")]
    C --> D["Consistency checks<br/>and search tests"]
    D --> E["Move backup<br/>to separate storage"]
    F["TOML configuration<br/>and environment data"] --> E
```

The backup includes tables, full-text indexes, embeddings, document metadata, and the revision history stored in SQLite. It does not include `config.toml`, environment variables, CA certificates, original documents, or external service configuration. Back up the necessary components separately and store API keys according to your established secrets protection policy.

A copy in the same directory and on the same storage device as the original is useful for diagnostics, but does not protect against failure of that device.

### 8.2. Checking the backup

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db stats
```

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" search \
  --source homelab --version 1.0 --mode keyword -- "RAIDZ2"
```

`MDOCS_DB_PATH` points to the backup file inside the container. This leaves the original database unchanged.

In the absence of concurrent updates, the counters should be identical. In the completed test, the backup contained 92 active documents, 94 revisions, 363 chunks, and 362 embeddings. A search for `RAIDZ2` returned the expected fragment.

**Note:** the `db stats` and `search` commands may initialize a new database if the specified file does not exist. Always check that the backup file exists first, for example in the diagnostic container. A valid JSON response containing counters is not proof that the correct backup was opened.

### 8.3. Restoring the database

There is no dedicated `db restore` command in `mdocs 0.1.1`. The simplest way to restore data is to create a new working copy from the verified backup and point the application to it as the database file. Both the original and the backup itself are then preserved.

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db backup /data/mdocs-restored.sqlite3
```

After checking the new file with `db stats` and `search` (as in the previous example), a separate MCP server can be started using the restored database:

```bash
podman run --rm -i --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-restored.sqlite3 \
  "$MDOCS_IMAGE" serve --transport stdio
```

The example starts the STDIO transport intended for use by an MCP client, not an interactive SQL shell. Keyword search does not require network access. Hybrid search and reranking require correctly configured services and connectivity.

Before switching a deployment to the restored database, stop previous processes using the original, update their configuration so that all use the same file, and check server operation. Do not replace the main file of a running database with another file.

Copying from another storage device should be performed using a closed, self-contained backup file with no concurrent writes to it. The restored database must have the proper permissions for the container user.

## 9. Index rebuilding and consistency checks

### 9.1. Rebuilding FTS5

`mdocs db rebuild` reconstructs the FTS5 index from the contents of the `chunks` table. According to the `mdocs 0.1.1` implementation, it executes the following special FTS5 command:

```sql
INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild');
```

Use the application's CLI to perform the operation rather than manually modifying tables. Example using a backup copy:

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db rebuild
```

Expected message:

```text
FTS5 rebuilt
```

| When to use it | When it is unnecessary |
| --- | --- |
| Diagnosed inconsistency between FTS5 and the `chunks` table. | Successful document indexing. |
| Repair or migration requiring reconstruction of the index. | Successful `--sync` synchronization. |
| Controlled diagnostics on a database copy. | Embedding generation or a change of embedding model. |
| | Successful backup or restoration of a consistent copy. |

Rebuilding FTS5 does not fetch documents again, change chunking, generate embeddings, remove inactive revisions, or repair arbitrary corruption of the complete SQLite file.

In the local test, we searched for `RAIDZ2` in the backup before and after `db rebuild`. The results were identical, as expected for a correctly functioning index.

### 9.2. Checking structure and relationships

In a `sqlite3 -readonly` session, preferably using a copy:

```sql
PRAGMA integrity_check;
PRAGMA foreign_key_check;
```

- `integrity_check` should return `ok` if SQLite does not detect issues covered by that operation.
- `foreign_key_check` should return an empty result if no defined foreign key constraints are violated.

These checks do not guarantee that all documentation has been correctly indexed, that embeddings match the current model, or that the external FTS5 index matches the contents of the `chunks` table.

FTS5 has an additional command to check that the index matches its external content table. It is a special SQLite command requiring a writable connection, so execute it **only on a copy dedicated to diagnostics**, not in a `-readonly` shell:

```sql
INSERT INTO chunks_fts(chunks_fts, rank)
VALUES('integrity-check', 1);
```

No error indicates that this check passed. If the check reports an issue, preserve a copy of the original and determine the scope of the inconsistency before potentially rebuilding FTS5.

## 10. Concurrency and database size

### 10.1. Concurrent access

The MCP server and a separate indexing process can use the same SQLite database. WAL mode allows readers to access committed data while the next document is being written.

```mermaid
sequenceDiagram
    participant I as Indexer
    participant D as SQLite
    participant M as MCP server
    I->>D: Write started
    M->>D: Document query
    D-->>M: Last committed revision
    I->>D: COMMIT
    M->>D: Next query
    D-->>M: New active revision
```

SQLite allows one writer at a time. `mdocs` uses `PRAGMA busy_timeout=30000` and a 30-second SQLite connection timeout. This does not guarantee that every operation completes within 30 seconds.

Run administrative tasks sequentially, especially synchronization tasks for the same namespace and version. Do not place an active WAL database on a network file system shared across different hosts; processes should use a local file system supporting the locking mechanisms required by SQLite.

### 10.2. Why does the database file grow?

- Additional documents create new chunks and FTS5 index records.
- Additional revisions leave the previous revisions in the database.
- Each new embedding model key may add another vector to every active chunk.
- Automatic document deactivation does not reclaim the storage occupied by their records or index entries.

```sql
PRAGMA page_size;
PRAGMA page_count;
PRAGMA freelist_count;
```

Page size and page count can be used to estimate the logical size of the main database. `freelist_count` reports the number of pages available for reuse. This does not automatically account for all data in WAL and SHM auxiliary files.

SQLite provides a `VACUUM` command that can compact the database after data has been physically deleted. It does not remove revisions simply because they are marked as inactive. `mdocs 0.1.1` provides no dedicated CLI compaction command; such maintenance requires a separate plan, a backup, and available disk space.

## 11. Administrative operations in version 0.1.1

| Command | Change made to the database |
| --- | --- |
| `mdocs db init` | Initializes the schema or checks its version. |
| `mdocs db stats` | Reads counters; initializes the database if it does not exist. |
| `mdocs db backup` | Creates a new backup file. |
| `mdocs db rebuild` | Rebuilds FTS5 from stored chunks. |
| `mdocs index` | Adds, updates, or refreshes revisions. |
| `mdocs index --sync` | Additionally deactivates missing documents after a complete local scan. |
| `mdocs embed` | Generates missing embeddings for active chunks using the current model key. |

There are no dedicated commands yet for physically deleting namespaces, removing inactive revisions, or forcing replacement of all embeddings associated with a given model key.

Do not treat manual deletion of SQL records as a standard method of managing the index. It may damage the revision history, invalidate stored document identifiers, or leave orphaned records if foreign keys are not enabled. Support for such operations is a subject of future development.

For more information, see [CLI reference](CLI-REFERENCE.md), [Troubleshooting](TROUBLESHOOTING.md), and [Roadmap](ROADMAP.md).

---

[Back to README](../README.md)
