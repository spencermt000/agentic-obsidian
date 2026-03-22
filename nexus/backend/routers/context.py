from fastapi import APIRouter
from pydantic import BaseModel
from ..database import get_db
from ..services.context import assemble_context

router = APIRouter(prefix="/api/context", tags=["context"])


class ContextRequest(BaseModel):
    task: str
    token_budget: int = 8000
    focus_block_ids: list[str] = []
    exclude_block_ids: list[str] = []
    max_depth: int = 3


@router.post("/compile")
def compile_context(body: ContextRequest):
    with get_db() as conn:
        return assemble_context(
            conn, body.task,
            token_budget=body.token_budget,
            focus_block_ids=body.focus_block_ids,
            exclude_block_ids=body.exclude_block_ids,
            max_depth=body.max_depth,
        )


@router.post("/preview")
def preview_context(body: ContextRequest):
    """Same as compile but returns only scores and titles, no content."""
    with get_db() as conn:
        result = assemble_context(
            conn, body.task,
            token_budget=body.token_budget,
            focus_block_ids=body.focus_block_ids,
            exclude_block_ids=body.exclude_block_ids,
            max_depth=body.max_depth,
        )
    # Strip content for preview
    for block in result["blocks"]:
        block.pop("content", None)
    return result
