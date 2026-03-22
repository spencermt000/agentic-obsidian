"""
Local embedding service using sentence-transformers + sqlite-vec (via apsw).

Embeds block content locally (no API calls) and stores vectors in SQLite
for fast cosine similarity search. Used by the context compiler for
hybrid retrieval (FTS5 keywords + semantic similarity).
"""

from __future__ import annotations
import struct
from ..database import get_db, get_vec_db

# Lazy-loaded model (heavy import, only load when needed)
_model = None
EMBEDDING_DIM = 384
MODEL_NAME = "all-MiniLM-L6-v2"


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def _serialize_vec(vec) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def embed_text(text: str) -> list[float]:
    model = _get_model()
    vec = model.encode(text, normalize_embeddings=True)
    return vec.tolist()


def embed_block_by_id(block_id: str):
    """Embed a single block's content and store the vector."""
    # Read block via standard sqlite3
    with get_db() as conn:
        row = conn.execute(
            "SELECT title, content FROM blocks WHERE id = ? AND archived = 0",
            (block_id,)
        ).fetchone()
    if not row:
        return

    text = f"{row['title']}\n{row['content']}" if row["content"] else row["title"]
    if not text.strip():
        return

    vec = embed_text(text)
    vec_bytes = _serialize_vec(vec)

    # Write vector via apsw (vec-enabled)
    with get_vec_db() as vconn:
        vconn.execute("DELETE FROM block_embeddings WHERE block_id = ?", (block_id,))
        vconn.execute(
            "INSERT INTO block_embeddings (block_id, embedding) VALUES (?, ?)",
            (block_id, vec_bytes)
        )


def embed_all_blocks(force: bool = False) -> int:
    """Embed all blocks. Returns count of blocks embedded."""
    # Get blocks that need embedding
    with get_db() as conn:
        if force:
            rows = conn.execute(
                "SELECT id, title, content FROM blocks WHERE archived = 0"
            ).fetchall()
        else:
            # Get all block IDs
            all_blocks = conn.execute(
                "SELECT id, title, content FROM blocks WHERE archived = 0"
            ).fetchall()
            rows = all_blocks  # We'll check which are already embedded below

    if not rows:
        return 0

    # Check which blocks already have embeddings
    if not force:
        with get_vec_db() as vconn:
            existing = set()
            for r in vconn.execute("SELECT block_id FROM block_embeddings"):
                existing.add(r[0])
            rows = [r for r in rows if r["id"] not in existing]

    if not rows:
        return 0

    model = _get_model()
    count = 0

    for row in rows:
        text = f"{row['title']}\n{row['content']}" if row["content"] else row["title"]
        if not text.strip():
            continue

        vec = model.encode(text, normalize_embeddings=True)
        vec_bytes = _serialize_vec(vec)

        with get_vec_db() as vconn:
            vconn.execute("DELETE FROM block_embeddings WHERE block_id = ?", (row["id"],))
            vconn.execute(
                "INSERT INTO block_embeddings (block_id, embedding) VALUES (?, ?)",
                (row["id"], vec_bytes)
            )
        count += 1

    return count


def semantic_search(query: str, limit: int = 20) -> list[dict]:
    """Search blocks by semantic similarity to a query."""
    query_vec = embed_text(query)
    query_bytes = _serialize_vec(query_vec)

    results = []
    with get_vec_db() as vconn:
        rows = vconn.execute("""
            SELECT block_id, distance
            FROM block_embeddings
            WHERE embedding MATCH ? AND k = ?
            ORDER BY distance
        """, (query_bytes, limit)).fetchall()

    if not rows:
        return []

    # Get block details via standard connection
    block_ids = [r[0] for r in rows]
    distances = {r[0]: r[1] for r in rows}

    with get_db() as conn:
        for bid in block_ids:
            block = conn.execute(
                "SELECT id, title, block_type, updated_at FROM blocks WHERE id = ? AND archived = 0",
                (bid,)
            ).fetchone()
            if block:
                distance = distances[bid]
                similarity = 1.0 - (distance / 2.0)
                results.append({
                    "block_id": block["id"],
                    "title": block["title"],
                    "block_type": block["block_type"],
                    "updated_at": block["updated_at"],
                    "similarity_score": round(similarity, 4),
                })

    return results


def hybrid_search(query: str, limit: int = 20,
                  fts_weight: float = 0.4, semantic_weight: float = 0.6) -> list[dict]:
    """Hybrid search combining FTS5 keyword search and semantic similarity."""
    # FTS5 search via standard sqlite3
    fts_results = {}
    with get_db() as conn:
        try:
            safe_query = query.replace('"', '""')
            fts_rows = conn.execute("""
                SELECT b.id, b.title, b.block_type, b.updated_at, rank
                FROM blocks_fts
                JOIN blocks b ON b.rowid = blocks_fts.rowid
                WHERE blocks_fts MATCH ? AND b.archived = 0
                ORDER BY rank
                LIMIT ?
            """, (safe_query, limit)).fetchall()

            if fts_rows:
                ranks = [abs(r["rank"]) for r in fts_rows]
                max_rank = max(ranks) if ranks else 1
                for r, rank_abs in zip(fts_rows, ranks):
                    fts_results[r["id"]] = {
                        "block_id": r["id"],
                        "title": r["title"],
                        "block_type": r["block_type"],
                        "updated_at": r["updated_at"],
                        "fts_score": 1.0 - (rank_abs / (max_rank + 0.001)),
                    }
        except Exception:
            pass

        # Fallback: word-by-word OR query
        if not fts_results:
            words = [w.strip() for w in query.split() if len(w.strip()) > 2]
            if words:
                or_query = " OR ".join(f'"{w}"' for w in words[:10])
                try:
                    fts_rows = conn.execute("""
                        SELECT b.id, b.title, b.block_type, b.updated_at, rank
                        FROM blocks_fts
                        JOIN blocks b ON b.rowid = blocks_fts.rowid
                        WHERE blocks_fts MATCH ? AND b.archived = 0
                        ORDER BY rank
                        LIMIT ?
                    """, (or_query, limit)).fetchall()

                    if fts_rows:
                        ranks = [abs(r["rank"]) for r in fts_rows]
                        max_rank = max(ranks) if ranks else 1
                        for r, rank_abs in zip(fts_rows, ranks):
                            fts_results[r["id"]] = {
                                "block_id": r["id"],
                                "title": r["title"],
                                "block_type": r["block_type"],
                                "updated_at": r["updated_at"],
                                "fts_score": 1.0 - (rank_abs / (max_rank + 0.001)),
                            }
                except Exception:
                    pass

    # Semantic search
    semantic_results = {}
    try:
        sem_rows = semantic_search(query, limit=limit)
        for r in sem_rows:
            semantic_results[r["block_id"]] = r
    except Exception:
        pass

    # Merge
    all_ids = set(fts_results.keys()) | set(semantic_results.keys())
    merged = []
    for block_id in all_ids:
        fts = fts_results.get(block_id, {})
        sem = semantic_results.get(block_id, {})

        fts_score = fts.get("fts_score", 0)
        sem_score = sem.get("similarity_score", 0)
        combined = fts_weight * fts_score + semantic_weight * sem_score

        merged.append({
            "block_id": block_id,
            "title": fts.get("title") or sem.get("title", ""),
            "block_type": fts.get("block_type") or sem.get("block_type", ""),
            "updated_at": fts.get("updated_at") or sem.get("updated_at", ""),
            "fts_score": round(fts_score, 4),
            "semantic_score": round(sem_score, 4),
            "combined_score": round(combined, 4),
        })

    merged.sort(key=lambda x: x["combined_score"], reverse=True)
    return merged[:limit]
