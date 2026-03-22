"""Search service layer."""

import sqlite3


def search_blocks(conn: sqlite3.Connection, query: str, limit: int = 30) -> list[dict]:
    """Full-text search across blocks using FTS5. Returns results with snippets."""
    rows = conn.execute("""
        SELECT b.id, b.title, b.block_type, b.updated_at,
               snippet(blocks_fts, 1, '<mark>', '</mark>', '...', 40) as snippet
        FROM blocks_fts
        JOIN blocks b ON b.rowid = blocks_fts.rowid
        WHERE blocks_fts MATCH ? AND b.archived = 0
        ORDER BY rank
        LIMIT ?
    """, (query, limit)).fetchall()
    return [dict(r) for r in rows]


def search_titles(conn: sqlite3.Connection, query: str, limit: int = 20) -> list[dict]:
    """Title-only search (LIKE-based) for autocomplete."""
    rows = conn.execute(
        "SELECT id, title FROM blocks WHERE title LIKE ? AND archived = 0 ORDER BY title LIMIT ?",
        (f"%{query}%", limit)
    ).fetchall()
    return [dict(r) for r in rows]
