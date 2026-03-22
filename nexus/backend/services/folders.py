"""Folder CRUD service layer."""

import sqlite3
from ..models import new_id, now_iso


def list_folders(conn: sqlite3.Connection) -> list[dict]:
    """List all folders ordered by name."""
    rows = conn.execute("SELECT * FROM folders ORDER BY name").fetchall()
    return [dict(r) for r in rows]


def create_folder(conn: sqlite3.Connection, *, name: str, parent_id: str | None = None) -> dict:
    """Create a new folder."""
    folder_id = new_id()
    ts = now_iso()
    conn.execute(
        "INSERT INTO folders (id, name, parent_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (folder_id, name, parent_id, ts, ts)
    )
    row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    return dict(row)


def update_folder(conn: sqlite3.Connection, folder_id: str, *,
                  name: str | None = None, parent_id: str | None = ...) -> dict | None:
    """Update a folder. Returns None if not found."""
    existing = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if not existing:
        return None
    new_name = name if name is not None else existing["name"]
    new_parent_id = parent_id if parent_id is not ... else existing["parent_id"]
    ts = now_iso()
    conn.execute(
        "UPDATE folders SET name = ?, parent_id = ?, updated_at = ? WHERE id = ?",
        (new_name, new_parent_id, ts, folder_id)
    )
    row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    return dict(row)


def delete_folder(conn: sqlite3.Connection, folder_id: str) -> bool:
    """Delete a folder. Orphaned blocks get folder_id=NULL, child folders reparent. Returns False if not found."""
    existing = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if not existing:
        return False
    conn.execute("UPDATE blocks SET folder_id = NULL WHERE folder_id = ?", (folder_id,))
    conn.execute(
        "UPDATE folders SET parent_id = ? WHERE parent_id = ?",
        (existing["parent_id"], folder_id)
    )
    conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
    return True
