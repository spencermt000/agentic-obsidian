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


# --- Assemble ---

class AssembleRequest(BaseModel):
    block_ids: list[str]
    title: str = ""


@router.post("/assemble", status_code=201)
def assemble_blocks(body: AssembleRequest):
    """Create a new note by assembling multiple atomic notes.
    Each source note's title becomes a ## heading with its content as body text.
    Wikilinks back to the source notes are included."""
    if len(body.block_ids) < 2:
        raise HTTPException(400, "Need at least 2 blocks to assemble")

    with get_db() as conn:
        sections = []
        source_titles = []
        for bid in body.block_ids:
            block = conn.execute(
                "SELECT id, title, content FROM blocks WHERE id = ? AND archived = 0",
                (bid,)
            ).fetchone()
            if not block:
                continue
            title = block["title"] or "Untitled"
            source_titles.append(title)
            section = f"## [[{title}]]\n\n{block['content']}" if block["content"] else f"## [[{title}]]"
            sections.append(section)

        if not sections:
            raise HTTPException(400, "No valid blocks found")

        assembled_content = "\n\n---\n\n".join(sections)
        assembled_title = body.title or " + ".join(source_titles[:3])
        if len(source_titles) > 3:
            assembled_title += f" + {len(source_titles) - 3} more"

        return block_svc.create_block(
            conn, title=assembled_title, content=assembled_content
        )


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
