"""Versioned SQLite storage with transactional external-content FTS5."""
from __future__ import annotations

# - hashlib: sha256 content hashing for change detection.
# - sqlite3: low-level DB driver.
# - contextlib.contextmanager: makes connect() a context manager.
# - dataclasses.dataclass: decorates Document.
# - datetime: UTC timestamps for fetched_at.
# - pathlib.Path: DB path.
import hashlib
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

# Current database schema version; init_db rejects any other version.
SCHEMA_VERSION = 1

# DDL for all tables plus the FTS5 trigger bookkeeping that keeps the full-text
# index in sync with chunk inserts/updates/deletes.
SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS documents (
 id INTEGER PRIMARY KEY, source TEXT NOT NULL, uri TEXT NOT NULL,
 title TEXT NOT NULL, version TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL,
 content_hash TEXT NOT NULL, mtime REAL, fetched_at TEXT NOT NULL,
 active INTEGER NOT NULL CHECK(active IN (0,1)),
 UNIQUE(source,uri,version,revision)
);
CREATE UNIQUE INDEX IF NOT EXISTS docs_active ON documents(source,uri,version) WHERE active=1;
CREATE TABLE IF NOT EXISTS chunks (
 id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 ordinal INTEGER NOT NULL, title TEXT NOT NULL, heading TEXT NOT NULL, text TEXT NOT NULL,
 UNIQUE(doc_id,ordinal)
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(title, heading, text,
 content='chunks', content_rowid='id', tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
 INSERT INTO chunks_fts(rowid,title,heading,text) VALUES(new.id,new.title,new.heading,new.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
 INSERT INTO chunks_fts(chunks_fts,rowid,title,heading,text)
 VALUES('delete',old.id,old.title,old.heading,old.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
 INSERT INTO chunks_fts(chunks_fts,rowid,title,heading,text)
 VALUES('delete',old.id,old.title,old.heading,old.text);
 INSERT INTO chunks_fts(rowid,title,heading,text) VALUES(new.id,new.title,new.heading,new.text);
END;
CREATE TABLE IF NOT EXISTS embeddings (
 chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
 model_key TEXT NOT NULL, dim INTEGER NOT NULL, vector BLOB NOT NULL,
 PRIMARY KEY(chunk_id,model_key)
);
"""


# An in-memory document: a uri, its extracted text, and whether the text is Markdown
# (affects chunking). Consumed by db.save_document and ingest.decode_document.
@dataclass(frozen=True)
class Document:
    """A single document ready to be stored.

    ``uri`` uniquely identifies it per source/version, ``text`` is the extracted
    body, ``markdown`` flags heading-aware chunking, ``mtime`` is the source mtime.
    Frozen dataclass returned by ingest.decode_document and passed to
    db.save_document.
    """
    uri: str
    title: str
    text: str
    markdown: bool = False
    mtime: float | None = None


# Opens the SQLite DB at path as a context manager: creates parent dirs, enables
# foreign keys + a busy timeout, and commits/rolls back the block. Always closes.
@contextmanager
def connect(path: Path):
    """Yield a SQLite connection that is always closed.

    Creates parent directories, sets row_factory to sqlite3.Row, enables foreign
    keys and a 30s busy timeout, and wraps the body in a transaction (commit on
    success, rollback on error). Yields a sqlite3.Connection.
    """
    path = path.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        with conn:
            yield conn
    finally:
        conn.close()


# Creates the DB schema if absent and validates the schema version.
def init_db(path: Path) -> None:
    """Initialize the database schema if it does not yet exist.

    Enables WAL, checks schema_version; raises RuntimeError if the stored version
    differs from SCHEMA_VERSION, else creates the schema inside a single
    BEGIN IMMEDIATE/COMMIT transaction. Returns nothing.
    """
    with connect(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='schema_version'").fetchone()
        if exists:
            versions = [r[0] for r in conn.execute("SELECT version FROM schema_version")]
            if versions != [SCHEMA_VERSION]:
                raise RuntimeError(f"Unsupported DB schema: {versions}")
            return
        conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA
                           + f"\nINSERT OR IGNORE INTO schema_version VALUES({SCHEMA_VERSION});\nCOMMIT;")


# Inserts or updates a document and its chunks. Detects no-op content via sha256
# hash, bumps revision on change, marks prior versions inactive. Returns a status
# string consumed by ingest.index_source's IndexReport.
def save_document(path: Path, source: str, version: str, doc: Document,
                  parts: list[tuple[str, str]]) -> str:
    """Persist or update one document and its chunks, returning a status string.

    Computes a sha256 over title/text/parts. If unchanged, reactivates the current
    revision and returns "unchanged"/"added". Otherwise marks prior revisions
    inactive, inserts a new revision, and copies parts into chunks; returns
    "updated"/"added". One of those four strings.
    """
    digest = hashlib.sha256((doc.title + "\0" + doc.text + "\0" +
                             repr(parts)).encode()).hexdigest()
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM documents WHERE source=? AND uri=? AND version=? "
                           "ORDER BY revision DESC LIMIT 1", (source, doc.uri, version)).fetchone()
        if row and row["content_hash"] == digest:
            conn.execute("UPDATE documents SET active=1,mtime=?,fetched_at=? WHERE id=?",
                         (doc.mtime, datetime.now(timezone.utc).isoformat(), row["id"]))
            return "unchanged" if row["active"] else "added"
        conn.execute("UPDATE documents SET active=0 WHERE source=? AND uri=? AND version=?",
                     (source, doc.uri, version))
        cur = conn.execute("INSERT INTO documents(source,uri,title,version,revision,content_hash,"
                           "mtime,fetched_at,active) VALUES(?,?,?,?,?,?,?,?,1)",
                           (source, doc.uri, doc.title, version, row["revision"] + 1 if row else 1,
                            digest, doc.mtime, datetime.now(timezone.utc).isoformat()))
        conn.executemany("INSERT INTO chunks(doc_id,ordinal,title,heading,text) VALUES(?,?,?,?,?)",
                         [(cur.lastrowid, i, doc.title, heading, text)
                          for i, (heading, text) in enumerate(parts)])
        return "updated" if row else "added"


# Deactivates documents for a source/version not seen in this run; used by
# ingest.index_source with --sync. Returns the count removed.
def remove_missing(path: Path, source: str, version: str, seen: set[str]) -> int:
    """Deactivate documents for a source/version absent from the current scan.

    Marks active documents whose uri is not in ``seen`` as inactive and returns
    how many were deactivated. Returns an int count.
    """
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT id,uri FROM documents WHERE source=? AND version=? AND active=1",
                            (source, version)).fetchall()
        gone = [(r["id"],) for r in rows if r["uri"] not in seen]
        conn.executemany("UPDATE documents SET active=0 WHERE id=?", gone)
        return len(gone)


# Rebuilds the FTS5 full-text index from the current chunks table.
def rebuild(path: Path) -> None:
    """Rebuild the FTS5 full-text search index from stored chunks.

    Sends the 'rebuild' command to the chunks_fts virtual table. Returns nothing.
    """
    with connect(path) as conn:
        conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild')")


# Returns index statistics: counts of active documents, all revisions, chunks,
# and embeddings.
def stats(path: Path) -> dict:
    """Return index counts as a dict of {label: int}.

    Keys: active_documents, revisions, chunks, embeddings. Returns a dict.
    """
    with connect(path) as conn:
        return {key: conn.execute(query).fetchone()[0] for key, query in {
            "active_documents": "SELECT count(*) FROM documents WHERE active=1",
            "revisions": "SELECT count(*) FROM documents",
            "chunks": "SELECT count(*) FROM chunks",
            "embeddings": "SELECT count(*) FROM embeddings",
        }.items()}


# Copies the SQLite DB to a destination path using SQLite's native backup API.
def backup(path: Path, destination: Path) -> None:
    """Back up the database to destination via SQLite's backup API.

    Raises FileExistsError if the destination exists; creates parent dirs.
    Returns nothing.
    """
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as src, connect(destination) as dst:
        src.backup(dst)
