"""Proposal system — human-in-the-loop approval for agent writes."""

import json
import sqlite3
from ..models import new_id, now_iso
from .events import log_event
from . import blocks as block_svc
from . import edges as edge_svc


def create_proposal(conn: sqlite3.Connection, *, proposal_type: str,
                    target_block_id: str | None, actor: str,
                    payload: dict, reason: str = "") -> dict:
    """Create a new proposal. Returns the proposal dict."""
    proposal_id = new_id()
    ts = now_iso()
    conn.execute(
        "INSERT INTO proposals (id, proposal_type, target_block_id, actor, payload, reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (proposal_id, proposal_type, target_block_id, actor, json.dumps(payload), reason, ts)
    )
    log_event(conn, event_type="proposal.created", entity_type="proposal",
              entity_id=proposal_id, actor=actor,
              payload={"proposal_type": proposal_type, "target_block_id": target_block_id})
    row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    d = dict(row)
    d["payload"] = json.loads(d["payload"])
    return d


def list_proposals(conn: sqlite3.Connection, *, status: str | None = None,
                   actor: str | None = None, target_block_id: str | None = None,
                   limit: int = 50, offset: int = 0) -> list[dict]:
    """List proposals with optional filters."""
    query = "SELECT * FROM proposals WHERE 1=1"
    params: list = []
    if status:
        query += " AND status = ?"
        params.append(status)
    if actor:
        query += " AND actor = ?"
        params.append(actor)
    if target_block_id:
        query += " AND target_block_id = ?"
        params.append(target_block_id)
    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else {}
        result.append(d)
    return result


def approve_proposal(conn: sqlite3.Connection, proposal_id: str,
                     resolved_by: str = "user") -> dict | None:
    """Approve a proposal and apply the change. Returns the updated proposal or None."""
    row = conn.execute("SELECT * FROM proposals WHERE id = ? AND status = 'pending'",
                       (proposal_id,)).fetchone()
    if not row:
        return None

    proposal = dict(row)
    payload = json.loads(proposal["payload"])
    ts = now_iso()

    # Apply the change based on proposal type
    if proposal["proposal_type"] == "create_block":
        block_svc.create_block(
            conn,
            title=payload.get("title", ""),
            content=payload.get("content", ""),
            block_type=payload.get("block_type", "note"),
        )
    elif proposal["proposal_type"] == "update_block":
        block_svc.update_block(
            conn, proposal["target_block_id"],
            title=payload.get("title"),
            content=payload.get("content"),
        )
    elif proposal["proposal_type"] == "create_edge":
        edge_svc.create_edge(
            conn,
            source_id=payload["source_id"],
            target_id=payload["target_id"],
            edge_type=payload.get("edge_type", "link"),
        )

    conn.execute(
        "UPDATE proposals SET status = 'approved', resolved_at = ?, resolved_by = ? WHERE id = ?",
        (ts, resolved_by, proposal_id)
    )
    log_event(conn, event_type="proposal.approved", entity_type="proposal",
              entity_id=proposal_id, actor=resolved_by,
              payload={"proposal_type": proposal["proposal_type"]})

    updated = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    d = dict(updated)
    d["payload"] = json.loads(d["payload"])
    return d


def reject_proposal(conn: sqlite3.Connection, proposal_id: str,
                    resolved_by: str = "user") -> dict | None:
    """Reject a proposal. Returns the updated proposal or None."""
    row = conn.execute("SELECT * FROM proposals WHERE id = ? AND status = 'pending'",
                       (proposal_id,)).fetchone()
    if not row:
        return None

    ts = now_iso()
    conn.execute(
        "UPDATE proposals SET status = 'rejected', resolved_at = ?, resolved_by = ? WHERE id = ?",
        (ts, resolved_by, proposal_id)
    )
    log_event(conn, event_type="proposal.rejected", entity_type="proposal",
              entity_id=proposal_id, actor=resolved_by)

    updated = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    d = dict(updated)
    d["payload"] = json.loads(d["payload"])
    return d


def bulk_resolve(conn: sqlite3.Connection, proposal_ids: list[str], action: str,
                 resolved_by: str = "user") -> list[dict]:
    """Approve or reject multiple proposals. Returns list of updated proposals."""
    results = []
    for pid in proposal_ids:
        if action == "approve":
            result = approve_proposal(conn, pid, resolved_by=resolved_by)
        else:
            result = reject_proposal(conn, pid, resolved_by=resolved_by)
        if result:
            results.append(result)
    return results
