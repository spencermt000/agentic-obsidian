"""Edge CRUD service layer."""

import sqlite3
from ..models import new_id, now_iso
from .events import log_event


def create_edge(conn: sqlite3.Connection, *, source_id: str, target_id: str,
                edge_type: str = "link") -> dict | None:
    """Create a typed edge. Returns None if it already exists or references are invalid."""
    edge_id = new_id()
    ts = now_iso()
    try:
        conn.execute(
            "INSERT INTO edges (id, source_id, target_id, edge_type, created_at) VALUES (?, ?, ?, ?, ?)",
            (edge_id, source_id, target_id, edge_type, ts)
        )
    except Exception:
        return None
    row = conn.execute("SELECT * FROM edges WHERE id = ?", (edge_id,)).fetchone()
    log_event(conn, event_type="edge.created", entity_type="edge",
              entity_id=edge_id, payload={"source_id": source_id, "target_id": target_id, "edge_type": edge_type})
    return dict(row)


def delete_edge(conn: sqlite3.Connection, edge_id: str) -> bool:
    """Delete an edge. Returns False if not found."""
    existing = conn.execute("SELECT * FROM edges WHERE id = ?", (edge_id,)).fetchone()
    if not existing:
        return False
    conn.execute("DELETE FROM edges WHERE id = ?", (edge_id,))
    log_event(conn, event_type="edge.deleted", entity_type="edge",
              entity_id=edge_id, payload={"source_id": existing["source_id"], "target_id": existing["target_id"]})
    return True
