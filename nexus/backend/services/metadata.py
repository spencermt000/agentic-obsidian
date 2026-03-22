"""Metadata CRUD service layer with actor tracking."""

import sqlite3
from ..models import new_id, now_iso
from .events import log_event


def set_metadata(conn: sqlite3.Connection, block_id: str, key: str, value: str,
                 actor: str = "user") -> dict:
    """Set a metadata key-value pair on a block (upsert)."""
    ts = now_iso()
    existing = conn.execute(
        "SELECT id FROM metadata WHERE block_id = ? AND key = ?",
        (block_id, key)
    ).fetchone()

    if existing:
        conn.execute(
            "UPDATE metadata SET value = ?, actor = ?, updated_at = ? WHERE id = ?",
            (value, actor, ts, existing["id"])
        )
        meta_id = existing["id"]
    else:
        meta_id = new_id()
        conn.execute(
            "INSERT INTO metadata (id, block_id, key, value, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (meta_id, block_id, key, value, actor, ts, ts)
        )

    row = conn.execute("SELECT * FROM metadata WHERE id = ?", (meta_id,)).fetchone()
    log_event(conn, event_type="metadata.set", entity_type="metadata",
              entity_id=meta_id, actor=actor, payload={"block_id": block_id, "key": key, "value": value})
    return dict(row)


def delete_metadata(conn: sqlite3.Connection, block_id: str, key: str) -> bool:
    """Delete a metadata entry. Returns False if not found."""
    existing = conn.execute(
        "SELECT id FROM metadata WHERE block_id = ? AND key = ?",
        (block_id, key)
    ).fetchone()
    if not existing:
        return False
    conn.execute("DELETE FROM metadata WHERE id = ?", (existing["id"],))
    log_event(conn, event_type="metadata.deleted", entity_type="metadata",
              entity_id=existing["id"], payload={"block_id": block_id, "key": key})
    return True


def get_metadata(conn: sqlite3.Connection, block_id: str) -> list[dict]:
    """Get all metadata for a block."""
    rows = conn.execute(
        "SELECT * FROM metadata WHERE block_id = ? ORDER BY key",
        (block_id,)
    ).fetchall()
    return [dict(r) for r in rows]


def get_blocks_by_key(conn: sqlite3.Connection, key: str) -> list[dict]:
    """Get all blocks that have a specific metadata key, with the value."""
    rows = conn.execute("""
        SELECT m.block_id, m.key, m.value, m.actor, m.updated_at,
               b.title, b.block_type
        FROM metadata m
        JOIN blocks b ON b.id = m.block_id
        WHERE m.key = ? AND b.archived = 0
        ORDER BY m.updated_at DESC
    """, (key,)).fetchall()
    return [dict(r) for r in rows]
