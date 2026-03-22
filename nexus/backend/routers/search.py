from fastapi import APIRouter, Query
from ..database import get_db
from ..services import search as search_svc

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("")
def search_blocks(q: str = Query(..., min_length=1)):
    with get_db() as conn:
        return search_svc.search_blocks(conn, q)


@router.get("/titles")
def search_titles(q: str = Query(..., min_length=1)):
    with get_db() as conn:
        return search_svc.search_titles(conn, q)
