from fastapi import APIRouter, HTTPException, Query
from ..database import get_db
from pydantic import BaseModel
from ..models import BlockCreate, BlockUpdate
from ..services import blocks as block_svc
from ..services import metadata as meta_svc

router = APIRouter(prefix="/api/blocks", tags=["blocks"])


@router.get("")
def list_blocks(
    block_type: str | None = None,
    folder_id: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    with get_db() as conn:
        return block_svc.list_blocks(conn, block_type=block_type, folder_id=folder_id,
                                     limit=limit, offset=offset)


@router.post("", status_code=201)
def create_block(body: BlockCreate):
    with get_db() as conn:
        return block_svc.create_block(conn, title=body.title, content=body.content,
                                      block_type=body.block_type, folder_id=body.folder_id)


@router.get("/{block_id}")
def get_block(block_id: str):
    with get_db() as conn:
        block = block_svc.get_block(conn, block_id)
        if not block:
            raise HTTPException(404, "Block not found")
        return block


@router.put("/{block_id}")
def update_block(block_id: str, body: BlockUpdate):
    with get_db() as conn:
        block = block_svc.update_block(conn, block_id, title=body.title,
                                       content=body.content, folder_id=body.folder_id)
        if not block:
            raise HTTPException(404, "Block not found")
        return block


@router.delete("/{block_id}")
def delete_block(block_id: str):
    with get_db() as conn:
        if not block_svc.delete_block(conn, block_id):
            raise HTTPException(404, "Block not found")
        return {"ok": True}


@router.get("/{block_id}/backlinks")
def get_backlinks(block_id: str):
    with get_db() as conn:
        return block_svc.get_backlinks(conn, block_id)


# --- Metadata sub-routes ---

class MetadataSet(BaseModel):
    value: str
    actor: str = "user"


@router.get("/{block_id}/metadata")
def get_metadata(block_id: str):
    with get_db() as conn:
        return meta_svc.get_metadata(conn, block_id)


@router.put("/{block_id}/metadata/{key:path}")
def set_metadata(block_id: str, key: str, body: MetadataSet):
    with get_db() as conn:
        return meta_svc.set_metadata(conn, block_id, key, body.value, actor=body.actor)


@router.delete("/{block_id}/metadata/{key:path}")
def delete_metadata(block_id: str, key: str):
    with get_db() as conn:
        if not meta_svc.delete_metadata(conn, block_id, key):
            raise HTTPException(404, "Metadata entry not found")
        return {"ok": True}
