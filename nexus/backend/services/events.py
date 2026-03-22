"""Event logging service layer."""

import json
import sqlite3
from ..models import new_id, now_iso


def log_event(conn: sqlite3.Connection, *, event_type: str, entity_type: str,
              entity_id: str, actor: str = "user", payload: dict | None = None):
    """Log an event to the event log."""
    conn.execute(
        "INSERT INTO events (id, event_type, entity_type, entity_id, actor, payload, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (new_id(), event_type, entity_type, entity_id, actor, json.dumps(payload or {}), now_iso())
    )


def list_events(conn: sqlite3.Connection, *, entity_id: str | None = None,
                entity_type: str | None = None, actor: str | None = None,
                event_type: str | None = None, since: str | None = None,
                limit: int = 50, offset: int = 0) -> list[dict]:
    """List events with optional filters."""
    query = "SELECT * FROM events WHERE 1=1"
    params: list = []

    if entity_id:
        query += " AND entity_id = ?"
        params.append(entity_id)
    if entity_type:
        query += " AND entity_type = ?"
        params.append(entity_type)
    if actor:
        query += " AND actor = ?"
        params.append(actor)
    if event_type:
        query += " AND event_type = ?"
        params.append(event_type)
    if since:
        query += " AND created_at > ?"
        params.append(since)

    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(query, params).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else {}
        result.append(d)
    return result
