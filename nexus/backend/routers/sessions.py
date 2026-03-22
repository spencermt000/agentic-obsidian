"""Multi-agent session endpoints."""

import threading
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from ..database import get_db
from ..services import session as session_svc
from ..services import settings as settings_svc


router = APIRouter(prefix="/api/sessions", tags=["sessions"])


class AgentConfig(BaseModel):
    name: str
    provider: str | None = None  # None = use default from settings
    model: str = ""
    api_key: str = ""  # Empty = use default from settings
    persona: str = ""
    base_url: str = ""


class SessionCreate(BaseModel):
    target_block_id: str | None = None
    task: str
    agents: list[AgentConfig]


@router.get("")
def list_sessions():
    return session_svc.list_sessions()


@router.post("", status_code=201)
def create_session(body: SessionCreate):
    if len(body.agents) < 2:
        raise HTTPException(400, "Need at least 2 agents")

    # Fill in defaults from settings for any agents without explicit config
    default_config = settings_svc.get_llm_config()

    agents = []
    for a in body.agents:
        agent = {
            "name": a.name,
            "provider": a.provider or default_config["provider"],
            "model": a.model or default_config.get("model", ""),
            "api_key": a.api_key or default_config.get("api_key", ""),
            "persona": a.persona,
            "base_url": a.base_url or default_config.get("ollama_base_url", "http://localhost:11434"),
        }
        agents.append(agent)

    session = session_svc.create_session(
        target_block_id=body.target_block_id,
        task=body.task,
        agents=agents,
    )
    return session


@router.get("/{session_id}")
def get_session(session_id: str):
    session = session_svc.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    # Mask API keys in agent configs
    for agent in session.get("agents", []):
        if agent.get("api_key"):
            agent["api_key"] = "***"
    return session


@router.post("/{session_id}/run")
def run_session(session_id: str):
    """Start running a session. Returns immediately, session runs in background."""
    session = session_svc.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if session["status"] == "running":
        raise HTTPException(409, "Session is already running")
    if session["status"] == "completed":
        raise HTTPException(409, "Session is already completed")

    # Run in background thread so the API returns immediately
    def _run():
        try:
            session_svc.run_session(session_id)
        except Exception as e:
            session_svc._update_session(session_id, status=f"error: {str(e)}")

    threading.Thread(target=_run, daemon=True).start()

    return {"status": "started", "session_id": session_id}


@router.delete("/{session_id}")
def delete_session(session_id: str):
    with get_db() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return {"ok": True}
