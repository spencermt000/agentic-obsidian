from fastapi import APIRouter
from ..database import get_db
from ..models import new_id, now_iso
from datetime import date

router = APIRouter(prefix="/api/daily", tags=["daily"])


def get_or_create_daily(conn, date_str: str) -> dict:
    row = conn.execute(
        "SELECT * FROM blocks WHERE title = ? AND block_type = 'daily' AND archived = 0",
        (date_str,)
    ).fetchone()
    if row:
        return dict(row)
    block_id = new_id()
    ts = now_iso()
    conn.execute(
        "INSERT INTO blocks (id, title, content, block_type, created_at, updated_at) VALUES (?, ?, '', 'daily', ?, ?)",
        (block_id, date_str, ts, ts)
    )
    return dict(conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone())


@router.get("/today")
def today():
    with get_db() as conn:
        return get_or_create_daily(conn, date.today().isoformat())


@router.get("/{date_str}")
def get_daily(date_str: str):
    with get_db() as conn:
        return get_or_create_daily(conn, date_str)
