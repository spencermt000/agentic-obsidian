from fastapi import APIRouter
from ..database import get_db
from ..services import metadata as meta_svc

router = APIRouter(prefix="/api/metadata", tags=["metadata"])


@router.get("/by-key/{key:path}")
def get_blocks_by_key(key: str):
    """Get all blocks that have a specific metadata key."""
    with get_db() as conn:
        return meta_svc.get_blocks_by_key(conn, key)
