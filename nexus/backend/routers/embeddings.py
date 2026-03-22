from fastapi import APIRouter, Query
from ..services import embeddings as embed_svc

router = APIRouter(prefix="/api/embeddings", tags=["embeddings"])


@router.post("/embed-all")
def embed_all_blocks(force: bool = False):
    """Embed all blocks (only new ones unless force=True)."""
    count = embed_svc.embed_all_blocks(force=force)
    return {"embedded": count}


@router.post("/embed/{block_id}")
def embed_block(block_id: str):
    """Embed a single block."""
    embed_svc.embed_block_by_id(block_id)
    return {"ok": True}


@router.get("/search")
def semantic_search(q: str = Query(..., min_length=1), limit: int = 10):
    """Semantic similarity search."""
    return embed_svc.semantic_search(q, limit=limit)


@router.get("/hybrid")
def hybrid_search(q: str = Query(..., min_length=1), limit: int = 10):
    """Hybrid search (FTS5 + semantic)."""
    return embed_svc.hybrid_search(q, limit=limit)
