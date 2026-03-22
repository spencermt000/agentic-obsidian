from fastapi import APIRouter, HTTPException
from ..database import get_db
from ..models import EdgeCreate
from ..services import edges as edge_svc

router = APIRouter(prefix="/api/edges", tags=["edges"])


@router.post("", status_code=201)
def create_edge(body: EdgeCreate):
    with get_db() as conn:
        edge = edge_svc.create_edge(conn, source_id=body.source_id,
                                    target_id=body.target_id, edge_type=body.edge_type)
        if not edge:
            raise HTTPException(409, "Edge already exists or invalid block reference")
        return edge


@router.delete("/{edge_id}")
def delete_edge(edge_id: str):
    with get_db() as conn:
        if not edge_svc.delete_edge(conn, edge_id):
            raise HTTPException(404, "Edge not found")
        return {"ok": True}
