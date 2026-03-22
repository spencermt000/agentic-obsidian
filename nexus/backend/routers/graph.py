from fastapi import APIRouter, Query
from ..database import get_db
from ..services.graph import get_local_graph, get_full_graph

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("")
def full_graph():
    with get_db() as conn:
        return get_full_graph(conn)


@router.get("/local/{block_id}")
def local_graph(block_id: str, depth: int = Query(2, le=5)):
    with get_db() as conn:
        return get_local_graph(conn, block_id, depth)
