from fastapi import APIRouter, HTTPException
from ..database import get_db
from ..models import FolderCreate, FolderUpdate
from ..services import folders as folder_svc

router = APIRouter(prefix="/api/folders", tags=["folders"])


@router.get("")
def list_folders():
    with get_db() as conn:
        return folder_svc.list_folders(conn)


@router.post("", status_code=201)
def create_folder(body: FolderCreate):
    with get_db() as conn:
        return folder_svc.create_folder(conn, name=body.name, parent_id=body.parent_id)


@router.put("/{folder_id}")
def update_folder(folder_id: str, body: FolderUpdate):
    with get_db() as conn:
        folder = folder_svc.update_folder(conn, folder_id, name=body.name, parent_id=body.parent_id)
        if not folder:
            raise HTTPException(404, "Folder not found")
        return folder


@router.delete("/{folder_id}")
def delete_folder(folder_id: str):
    with get_db() as conn:
        if not folder_svc.delete_folder(conn, folder_id):
            raise HTTPException(404, "Folder not found")
        return {"ok": True}
