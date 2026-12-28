"""Keyword, optional vector fusion/reranking, and bounded retrieval."""
from __future__ import annotations

# - hashlib: derives embedding model keys.
# - json: serializes remote payloads and size budgeting.
# - logging: module logger (LOG).
# - re: tokenizes queries for FTS.
# - dataclasses: builds SearchResult from query rows.
import hashlib
import json
import logging
import re
from dataclasses import asdict, dataclass

# - numpy: vector math for embedding/similarity search.
import numpy as np

from .config import Settings
from .db import connect, init_db
from .ingest import client, response_bytes

# Module logger.
LOG = logging.getLogger(__name__)
# Column list reused across SELECTs.
FIELDS = """c.id AS chunk_id,c.doc_id,c.ordinal,c.title,c.heading,c.text,
 d.source,d.uri,d.version,d.revision,d.active"""
# FROM/JOIN fragment reused across SELECTs.
JOIN = " FROM chunks c JOIN documents d ON c.doc_id=d.id "


# One search hit with ranking metadata. Returned to cli.search and the MCP tools.
@dataclass
class SearchResult:
    """A single search hit with ranking and citation metadata.

    Identifies the chunk (chunk_id, doc_id, ordinal), its document (source, uri,
    version, revision), the ranked snippet/score, and the retrieval method
    (bm25/rrf/rerank). Built in search() and serialized via asdict() in
    search_payload()/cli.emit().
    """
    chunk_id: int
    doc_id: int
    ordinal: int
    title: str
    heading: str
    source: str
    uri: str
    version: str
    revision: int
    snippet: str
    score: float
    method: str


# Builds a SQL WHERE clause and params from optional source/version filters.
def filters(source: str | None, version: str | None, history: bool = False):
    """Build a WHERE clause and parameter list for document filters.

    Uses d.active=1 by default (all revisions when history=True); adds source/
    version equality predicates when provided. Returns (where_sql, params_list).
    """
    where = ["1=1" if history else "d.active=1"]
    values = []
    for field, value in (("source", source), ("version", version)):
        if value is not None:
            where.append(f"d.{field}=?")
            values.append(value)
    return " AND ".join(where), values


# Converts a query into a case-sensitive FTS5 match of quoted words.
def fts_query(query: str) -> str:
    """Tokenize a query into an FTS5 MATCH expression of quoted words.

    Keeps up to 64 unique word tokens and raises ValueError on an empty query.
    Returns a str.
    """
    words = re.findall(r"[^\W_]+", query, flags=re.UNICODE)[:64]
    if not words:
        raise ValueError("query must contain at least one word")
    return " OR ".join('"' + word + '"' for word in dict.fromkeys(words))


# Runs a BM25 full-text ranking query over chunks.
def bm25(cfg: Settings, query: str, k: int, source=None, version=None):
    """Run a BM25-ranked full-text search over active chunks.

    Joins chunks, documents, and chunks_fts, returns ranked rows with a snippet
    excerpt and bm25 rank. Returns a list of sqlite3.Row.
    """
    where, params = filters(source, version)
    with connect(cfg.db_path) as conn:
        return conn.execute(
            "SELECT " + FIELDS + ",snippet(chunks_fts,2,'[',']',' … ',40) AS excerpt,"
            "bm25(chunks_fts,3.0,2.0,1.0) AS rank" + JOIN +
            "JOIN chunks_fts ON chunks_fts.rowid=c.id WHERE chunks_fts MATCH ? AND " + where
            + " ORDER BY rank,c.id LIMIT ?", [fts_query(query), *params, k]).fetchall()


# Builds the Authorization header dict for remote LLM calls.
def headers(cfg: Settings) -> dict:
    """Return the Authorization header dict for authenticated LLM calls.

    Includes a Bearer token from cfg.api_key only when set. Returns a dict.
    """
    key = cfg.api_key.get_secret_value()
    return {"Authorization": f"Bearer {key}"} if key else {}


# POSTs JSON to a remote endpoint and parses the JSON response, size-limited.
def remote_post(cfg: Settings, url: str, data: dict):
    """POST data to a remote endpoint and return the parsed JSON body.

    Uses a bounded client, Bearer auth via headers(), and enforces
    cfg.max_download_bytes. Returns the decoded dict.
    """
    with client(cfg) as http, http.stream("POST", url, headers=headers(cfg), json=data) as response:
        return json.loads(response_bytes(response, cfg.max_download_bytes))


# Calls the embedding endpoint and returns validated, L2-normalized vectors.
def embed(cfg: Settings, inputs: list[str]) -> list[np.ndarray]:
    """Call the embedding endpoint and return normalized, validated vectors.

    Sorts by index, validates shape/dimensions/finiteness/norm, L2-normalizes each
    vector, and raises ValueError on any anomaly. Returns list[np.ndarray].
    """
    result = remote_post(cfg, cfg.embedding_url, {"model": cfg.embedding_model, "input": inputs})
    items = sorted(result["data"], key=lambda x: x["index"])
    if [v["index"] for v in items] != list(range(len(inputs))):
        raise ValueError("embedding response has unexpected indices")
    vectors = []
    for item in items:
        vector = np.asarray(item["embedding"], dtype="<f4")
        if vector.ndim != 1 or not 1 <= vector.size <= 32768 or not np.isfinite(vector).all():
            raise ValueError("invalid embedding")
        norm = float(np.linalg.norm(vector))
        if not np.isfinite(norm) or norm == 0:
            raise ValueError("invalid embedding norm")
        vectors.append(vector / norm)
    if len({v.size for v in vectors}) != 1:
        raise ValueError("embedding dimensions differ")
    return vectors


# Derives a stable key identifying an embedding model/endpoint pair.
def model_key(cfg: Settings) -> str:
    """Derive a stable key for an embedding endpoint/model pair.

    Returns a hex sha256 digest of the url and model name.
    """
    return hashlib.sha256(f"{cfg.embedding_url}\0{cfg.embedding_model}".encode()).hexdigest()


# Generates embeddings for all chunks missing them and stores them in the DB.
def backfill(cfg: Settings) -> int:
    """Generate and store embeddings for chunks missing them.

    Paginates active chunks without an embedding for cfg.model_key, embeds each
    batch, and INSERT OR REPLACEs vectors. Returns the total count created.
    """
    init_db(cfg.db_path)
    count = 0
    key = model_key(cfg)
    while True:
        with connect(cfg.db_path) as conn:
            rows = conn.execute("SELECT c.id,c.title,c.heading,c.text" + JOIN +
                                "LEFT JOIN embeddings e ON e.chunk_id=c.id AND e.model_key=? "
                                "WHERE d.active=1 AND e.chunk_id IS NULL ORDER BY c.id LIMIT ?",
                                (key, cfg.embedding_batch)).fetchall()
        if not rows:
            return count
        vectors = embed(cfg, ["\n".join((r["title"], r["heading"], r["text"])) for r in rows])
        with connect(cfg.db_path) as conn:
            conn.executemany("INSERT OR REPLACE INTO embeddings VALUES(?,?,?,?)",
                             [(r["id"], key, v.size, v.astype("<f4").tobytes())
                              for r, v in zip(rows, vectors)])
        count += len(rows)


# Finds the k nearest chunks by cosine similarity via a min-heap.
def vector_search(cfg: Settings, query: str, k: int, source, version):
    """Return the k nearest chunks by dot-product similarity to the query vector.

    Embeds the query, streams chunk vectors, and keeps the top-k with a bounded
    heap. Returns a list of rows sorted by score descending.
    """
    import heapq

    vector = embed(cfg, [query])[0]
    where, params = filters(source, version)
    top = []
    with connect(cfg.db_path) as conn:
        cursor = conn.execute("SELECT " + FIELDS + ",e.vector,e.dim" + JOIN +
                              "JOIN embeddings e ON e.chunk_id=c.id WHERE e.model_key=? AND e.dim=? AND "
                              + where, [model_key(cfg), vector.size, *params])
        for batch in iter(lambda: cursor.fetchmany(256), []):
            valid = [r for r in batch if len(r["vector"]) == 4 * vector.size]
            if not valid:
                continue
            matrix = np.stack([np.frombuffer(r["vector"], dtype="<f4") for r in valid])
            for row, score in zip(valid, matrix @ vector):
                val = (float(score), row["chunk_id"], row)
                if len(top) < k:
                    heapq.heappush(top, val)
                elif val[:2] > top[0][:2]:
                    heapq.heapreplace(top, val)
    return [row for _, _, row in sorted(top, reverse=True)]


# Reorders candidate rows by a remote reranker's relevance scores.
def rerank(cfg: Settings, query: str, rows: list):
    """Reorder candidate rows by remote reranker relevance scores.

    Validates indices/scores, drops invalid entries, and returns rows sorted by
    descending score. Returns a list of (row, score) pairs.
    """
    result = remote_post(cfg, cfg.rerank_url, {"model": cfg.rerank_model, "query": query,
                         "documents": [r["text"] for r in rows], "top_n": len(rows)})
    items = result["results"]
    indices = set()
    ranked = []
    for item in items:
        i = item["index"]
        score = float(item["relevance_score"])
        if type(i) is not int or i in indices or not 0 <= i < len(rows) or not np.isfinite(score):
            raise ValueError("invalid rerank response")
        indices.add(i)
        ranked.append((rows[i], score))
    if not ranked:
        raise ValueError("empty rerank response")
    return sorted(ranked, key=lambda x: x[1], reverse=True)


# Orchestrates lexical BM25 with optional vector fusion (RRF) and reranking.
def search(cfg: Settings, query: str, limit: int = 10, source: str | None = None,
           version: str | None = None, mode: str = "auto") -> list[SearchResult]:
    """Combine BM25 with optional semantic fusion and reranking into ranked hits.

    mode auto/keyword/hybrid; hybrid (or auto+semantic) fuses via reciprocal rank
    fusion, optional rerank reorders, and results are truncated to limit. Returns a
    list[SearchResult] (empty if no matches).
    """
    if not 1 <= limit <= 100 or not 1 <= len(query) <= 2000:
        raise ValueError("query must contain 1–2000 characters; limit must be 1–100")
    if mode not in ("auto", "keyword", "hybrid"):
        raise ValueError("invalid search mode")
    init_db(cfg.db_path)
    k = max(cfg.candidate_k, limit)
    lexical = bm25(cfg, query, k, source, version)
    selected = [(r, -float(r["rank"])) for r in lexical]
    method = "bm25"
    hybrid = mode == "hybrid" or (mode == "auto" and cfg.semantic)
    if hybrid:
        try:
            semantic = vector_search(cfg, query, k, source, version)
            if semantic:
                scores: dict[int, float] = {}
                rows = {}
                for group in (semantic, lexical):
                    for rank, row in enumerate(group, start=1):
                        cid = row["chunk_id"]
                        scores[cid] = scores.get(cid, 0) + 1 / (60 + rank)
                        rows[cid] = row
                selected = sorted([(rows[cid], score) for cid, score in scores.items()],
                                  key=lambda x: x[1], reverse=True)[:k]
                method = "rrf"
        except Exception as exc:
            LOG.warning("Semantic retrieval unavailable (%s); using BM25", type(exc).__name__)
    if cfg.rerank and mode != "keyword" and selected:
        try:
            selected = rerank(cfg, query, [r for r, _ in selected])
            method += "+rerank"
        except Exception as exc:
            LOG.warning("Reranking unavailable (%s); preserving %s order", type(exc).__name__, method)
    result = []
    for row, score in selected[:limit]:
        snippet = row["excerpt"] if "excerpt" in row.keys() else row["text"][:500]
        result.append(SearchResult(row["chunk_id"], row["doc_id"], row["ordinal"], row["title"],
                                   row["heading"], row["source"], row["uri"], row["version"],
                                   row["revision"], snippet, round(score, 9), method))
    return result


# Estimates JSON payload size as a UTF-8 byte budget (not model tokenization).
def size(value: dict) -> int:
    """Estimate the UTF-8 byte size of a JSON-serializable value.

    Used to enforce output budgets. Returns an int.
    """
    # Conservative UTF-8 byte budget, not model-specific tokenization.
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


# Trims snippets so a search result list fits an output byte budget.
def search_payload(results: list[SearchResult], budget: int) -> dict:
    """Build a result payload that fits ``budget`` bytes, shrinking snippets as needed.

    Binary-search-truncates snippets while keeping citations; flags truncated and
    returns the count. Returns a dict {results, truncated, returned}.
    """
    payload = {"results": [], "truncated": False, "returned": 0}
    for result in results:
        item = asdict(result)
        candidate = {**payload, "results": [*payload["results"], item], "returned": payload["returned"] + 1,
                     "truncated": True}
        if size(candidate) > budget:
            # Try to retain the citation even if the snippet must shrink.
            low, high = 0, len(item["snippet"])
            original = item["snippet"]
            while low < high:
                mid = (low + high + 1) // 2
                item["snippet"] = original[:mid]
                if size(candidate) <= budget:
                    low = mid
                else:
                    high = mid - 1
            item["snippet"] = original[:low]
            if size(candidate) <= budget:
                payload = candidate
            payload["truncated"] = True
            return payload
        payload = candidate
    payload["truncated"] = False
    return payload


# Streams a single document's chunks within an output byte budget, with pagination.
def get_document(cfg: Settings, doc_id: int, offset: int = 0, char_offset: int = 0,
                 max_chunks: int = 20, budget: int = 6000) -> dict:
    """Fetch one document and paginated chunks within an output byte budget.

    Validates inputs, loads the doc + chunks from offset, and binary-search-truncates
    text to fit budget, returning next_offset/next_char_offset to resume. Returns a
    dict {document, chunks, truncated, next_offset, next_char_offset}.
    """
    if doc_id < 1 or offset < 0 or char_offset < 0 or not 1 <= max_chunks <= 100:
        raise ValueError("invalid document ID or pagination")
    init_db(cfg.db_path)
    with connect(cfg.db_path) as conn:
        doc = conn.execute("SELECT id,source,uri,title,version,revision,active,fetched_at "
                           "FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None:
            raise ValueError(f"document {doc_id} not found")
        rows = conn.execute("SELECT ordinal,heading,text FROM chunks WHERE doc_id=? AND ordinal>=? "
                            "ORDER BY ordinal LIMIT ?", (doc_id, offset, max_chunks + 1)).fetchall()
    result = {"document": dict(doc), "chunks": [], "truncated": False,
              "next_offset": None, "next_char_offset": 0}
    if size(result) >= budget:
        raise ValueError("budget too small for document metadata; increase max_output_tokens")
    for row in rows[:max_chunks]:
        start = char_offset if row["ordinal"] == offset else 0
        if start > len(row["text"]):
            raise ValueError("char_offset exceeds selected chunk length")
        remaining = row["text"][start:]
        entry = {"ordinal": row["ordinal"], "heading": row["heading"], "text": remaining}
        result["chunks"].append(entry)
        result["truncated"] = True
        result["next_offset"] = row["ordinal"] + 1
        result["next_char_offset"] = 0
        if size(result) > budget:
            low, high = 0, len(remaining)
            result["next_offset"] = row["ordinal"]
            while low < high:
                mid = (low + high + 1) // 2
                entry["text"] = remaining[:mid]
                result["next_char_offset"] = start + mid
                if size(result) <= budget:
                    low = mid
                else:
                    high = mid - 1
            entry["text"] = remaining[:low]
            result["next_char_offset"] = start + low
            if not low:
                result["chunks"].pop()
                if not result["chunks"]:
                    raise ValueError("budget too small for chunk metadata; increase max_output_tokens")
            return result
    result["truncated"] = len(rows) > max_chunks
    if not result["truncated"]:
        result["next_offset"] = None
    return result


# Lists indexed source names and versions with document counts.
def list_sources(cfg: Settings) -> list[dict]:
    """List active source/version pairs with their document counts.

    Returns a list of dicts {source, version, documents} ordered by source, version.
    """
    init_db(cfg.db_path)
    with connect(cfg.db_path) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT source,version,count(*) AS documents FROM documents WHERE active=1 "
            "GROUP BY source,version ORDER BY source,version")]
