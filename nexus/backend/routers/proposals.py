from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from ..database import get_db
from ..services import proposals as proposal_svc


router = APIRouter(prefix="/api/proposals", tags=["proposals"])


class ProposalCreate(BaseModel):
    proposal_type: str
    target_block_id: str | None = None
    actor: str
    payload: dict = {}
    reason: str = ""


class BulkResolve(BaseModel):
    ids: list[str]
    action: str  # "approve" or "reject"


@router.get("")
def list_proposals(
    status: str | None = None,
    actor: str | None = None,
    target_block_id: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    with get_db() as conn:
        return proposal_svc.list_proposals(
            conn, status=status, actor=actor,
            target_block_id=target_block_id, limit=limit, offset=offset,
        )


@router.post("", status_code=201)
def create_proposal(body: ProposalCreate):
    with get_db() as conn:
        return proposal_svc.create_proposal(
            conn, proposal_type=body.proposal_type,
            target_block_id=body.target_block_id, actor=body.actor,
            payload=body.payload, reason=body.reason,
        )


@router.put("/{proposal_id}/approve")
def approve_proposal(proposal_id: str):
    with get_db() as conn:
        result = proposal_svc.approve_proposal(conn, proposal_id)
        if not result:
            raise HTTPException(404, "Proposal not found or already resolved")
        return result


@router.put("/{proposal_id}/reject")
def reject_proposal(proposal_id: str):
    with get_db() as conn:
        result = proposal_svc.reject_proposal(conn, proposal_id)
        if not result:
            raise HTTPException(404, "Proposal not found or already resolved")
        return result


@router.post("/bulk")
def bulk_resolve(body: BulkResolve):
    with get_db() as conn:
        return proposal_svc.bulk_resolve(conn, body.ids, body.action)
