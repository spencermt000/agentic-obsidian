"""Block CRUD service layer. All functions accept a sqlite3 connection."""

import sqlite3
import threading
from ..models import new_id, now_iso
from .markdown import extract_wikilinks
from .events import log_event


def _async_embed(block_id: str):
    """Embed a block in a background thread (non-blocking)."""
    def _run():
        try:
            from .embeddings import embed_block_by_id
            embed_block_by_id(block_id)
        except Exception:
            pass  # Embedding failures shouldn't break block operations
    threading.Thread(target=_run, daemon=True).start()


def sync_wikilink_edges(conn: sqlite3.Connection, block_id: str, content: str):
    """Extract wikilinks from content and sync edges."""
    titles = extract_wikilinks(content)

    # Resolve titles to block IDs, creating stubs if needed
    target_ids = set()
    for title in titles:
        row = conn.execute(
            "SELECT id FROM blocks WHERE title = ? COLLATE NOCASE AND archived = 0",
            (title,)
        ).fetchone()
        if row:
            target_id = row["id"]
        else:
            target_id = new_id()
            ts = now_iso()
            conn.execute(
                "INSERT INTO blocks (id, title, content, block_type, created_at, updated_at) VALUES (?, ?, '', 'note', ?, ?)",
                (target_id, title, ts, ts)
            )
        if target_id != block_id:
            target_ids.add(target_id)

    # Get existing link edges from this block
    existing = conn.execute(
        "SELECT id, target_id FROM edges WHERE source_id = ? AND edge_type = 'link'",
        (block_id,)
    ).fetchall()
    existing_targets = {row["target_id"]: row["id"] for row in existing}

    # Add new edges
    ts = now_iso()
    for tid in target_ids:
        if tid not in existing_targets:
            conn.execute(
                "INSERT INTO edges (id, source_id, target_id, edge_type, created_at) VALUES (?, ?, ?, 'link', ?)",
                (new_id(), block_id, tid, ts)
            )

    # Remove stale edges
    for tid, eid in existing_targets.items():
        if tid not in target_ids:
            conn.execute("DELETE FROM edges WHERE id = ?", (eid,))


def list_blocks(conn: sqlite3.Connection, *, block_type: str | None = None,
                folder_id: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
    """List non-archived blocks with optional filters."""
    query = "SELECT * FROM blocks WHERE archived = 0"
    params: list = []
    if block_type:
        query += " AND block_type = ?"
        params.append(block_type)
    if folder_id:
        query += " AND folder_id = ?"
        params.append(folder_id)
    query += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def create_block(conn: sqlite3.Connection, *, title: str = "", content: str = "",
                 block_type: str = "note", folder_id: str | None = None) -> dict:
    """Create a new block, syncing wikilink edges if content is provided."""
    block_id = new_id()
    ts = now_iso()
    conn.execute(
        "INSERT INTO blocks (id, title, content, block_type, folder_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (block_id, title, content, block_type, folder_id, ts, ts)
    )
    if content:
        sync_wikilink_edges(conn, block_id, content)
    row = conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
    log_event(conn, event_type="block.created", entity_type="block",
              entity_id=block_id, payload={"title": title, "block_type": block_type})
    _async_embed(block_id)
    return dict(row)


def get_block(conn: sqlite3.Connection, block_id: str) -> dict | None:
    """Get a single block with edges and metadata. Returns None if not found."""
    row = conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
    if not row:
        return None
    block = dict(row)
    edges = conn.execute(
        "SELECT * FROM edges WHERE source_id = ? OR target_id = ?",
        (block_id, block_id)
    ).fetchall()
    block["edges"] = [dict(e) for e in edges]
    meta = conn.execute(
        "SELECT * FROM metadata WHERE block_id = ?", (block_id,)
    ).fetchall()
    block["metadata"] = [dict(m) for m in meta]
    return block


def get_block_by_title(conn: sqlite3.Connection, title: str) -> dict | None:
    """Get a block by title (case-insensitive). Returns None if not found."""
    row = conn.execute(
        "SELECT * FROM blocks WHERE title = ? COLLATE NOCASE AND archived = 0",
        (title,)
    ).fetchone()
    if not row:
        return None
    return get_block(conn, row["id"])


def update_block(conn: sqlite3.Connection, block_id: str, *,
                 title: str | None = None, content: str | None = None,
                 folder_id: str | None = None) -> dict | None:
    """Update a block. Returns None if not found. Fields that are None are left unchanged."""
    existing = conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
    if not existing:
        return None

    new_title = title if title is not None else existing["title"]
    new_content = content if content is not None else existing["content"]
    new_folder_id = folder_id if folder_id is not None else existing["folder_id"]
    if new_folder_id == '':
        new_folder_id = None
    ts = now_iso()
    conn.execute(
        "UPDATE blocks SET title = ?, content = ?, folder_id = ?, updated_at = ? WHERE id = ?",
        (new_title, new_content, new_folder_id, ts, block_id)
    )
    sync_wikilink_edges(conn, block_id, new_content)
    row = conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
    log_event(conn, event_type="block.updated", entity_type="block",
              entity_id=block_id, payload={"title": new_title})
    _async_embed(block_id)
    return dict(row)


def delete_block(conn: sqlite3.Connection, block_id: str) -> bool:
    """Soft-delete (archive) a block. Returns False if not found."""
    existing = conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
    if not existing:
        return False
    conn.execute(
        "UPDATE blocks SET archived = 1, updated_at = ? WHERE id = ?",
        (now_iso(), block_id)
    )
    log_event(conn, event_type="block.archived", entity_type="block",
              entity_id=block_id, payload={"title": existing["title"]})
    return True


def get_backlinks(conn: sqlite3.Connection, block_id: str) -> list[dict]:
    """Get all blocks that link TO this block."""
    rows = conn.execute("""
        SELECT b.*, e.edge_type FROM blocks b
        JOIN edges e ON b.id = e.source_id
        WHERE e.target_id = ? AND b.archived = 0
        ORDER BY b.updated_at DESC
    """, (block_id,)).fetchall()
    return [dict(r) for r in rows]
