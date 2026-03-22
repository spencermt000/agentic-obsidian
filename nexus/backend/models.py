from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
import uuid


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


class BlockCreate(BaseModel):
    title: str = ""
    content: str = ""
    block_type: str = "note"
    folder_id: Optional[str] = None


class BlockUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    folder_id: Optional[str] = None


class FolderCreate(BaseModel):
    name: str
    parent_id: Optional[str] = None


class FolderUpdate(BaseModel):
    name: Optional[str] = None
    parent_id: Optional[str] = None


class BlockResponse(BaseModel):
    id: str
    title: str
    content: str
    block_type: str
    created_at: str
    updated_at: str
    archived: int = 0


class EdgeCreate(BaseModel):
    source_id: str
    target_id: str
    edge_type: str = "link"


class EdgeResponse(BaseModel):
    id: str
    source_id: str
    target_id: str
    edge_type: str
    created_at: str


class GraphResponse(BaseModel):
    nodes: list[dict]
    edges: list[dict]
