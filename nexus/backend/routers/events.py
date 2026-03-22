from fastapi import APIRouter, Query
from ..database import get_db
from ..services import events as event_svc

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("")
def list_events(
    entity_id: str | None = None,
    entity_type: str | None = None,
    actor: str | None = None,
    event_type: str | None = None,
    since: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    with get_db() as conn:
        return event_svc.list_events(
            conn, entity_id=entity_id, entity_type=entity_type,
            actor=actor, event_type=event_type, since=since,
            limit=limit, offset=offset,
        )


@router.get("/since")
def events_since(t: str = Query(..., description="ISO 8601 timestamp")):
    """Get all events since a given timestamp."""
    with get_db() as conn:
        return event_svc.list_events(conn, since=t, limit=200)
