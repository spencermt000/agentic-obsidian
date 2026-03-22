"""Agent and chat endpoints — LLM-powered interactions with the knowledge base."""

import json
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from ..database import get_db
from ..models import new_id, now_iso
from ..services import agent as agent_svc
from ..services import settings as settings_svc

router = APIRouter(prefix="/api/agent", tags=["agent"])


# --- Models ---

class ChatMessage(BaseModel):
    message: str
    active_block_id: str | None = None
    conversation_id: str | None = None


class AgentAction(BaseModel):
    action: str  # "summarize", "tag", "analyze_all"
    block_id: str | None = None
    limit: int = 20


class LLMConfig(BaseModel):
    provider: str | None = None
    model: str | None = None
    api_key: str | None = None
    ollama_base_url: str | None = None


# --- Settings ---

@router.get("/settings")
def get_settings():
    config = settings_svc.get_llm_config()
    # Mask API key for safety
    if config.get("api_key"):
        key = config["api_key"]
        config["api_key_preview"] = key[:8] + "..." + key[-4:] if len(key) > 12 else "***"
    else:
        config["api_key_preview"] = ""
    config.pop("api_key", None)
    return config


@router.put("/settings")
def update_settings(body: LLMConfig):
    settings_svc.set_llm_config(
        provider=body.provider, model=body.model,
        api_key=body.api_key, ollama_base_url=body.ollama_base_url,
    )
    return get_settings()


# --- Conversations ---

def _ensure_conversations_table():
    """Create conversations and chat_messages tables if needed."""
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                tool_calls TEXT DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_chat_conv ON chat_messages(conversation_id);
        """)


@router.get("/conversations")
def list_conversations():
    _ensure_conversations_table()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT 50"
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(conversation_id: str):
    _ensure_conversations_table()
    with get_db() as conn:
        conv = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not conv:
            raise HTTPException(404, "Conversation not found")
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE conversation_id = ? ORDER BY created_at",
            (conversation_id,)
        ).fetchall()
        messages = []
        for r in rows:
            d = dict(r)
            d["tool_calls"] = json.loads(d["tool_calls"]) if d["tool_calls"] else []
            messages.append(d)
        return {"conversation": dict(conv), "messages": messages}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str):
    _ensure_conversations_table()
    with get_db() as conn:
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return {"ok": True}


# --- Chat ---

@router.post("/chat")
def chat_endpoint(body: ChatMessage):
    """Send a message to the agent and get a response. Creates/continues a conversation."""
    _ensure_conversations_table()

    config = settings_svc.get_llm_config()
    if not config["provider"]:
        raise HTTPException(400, "No LLM provider configured. Set one in Agent Settings.")
    if config["provider"] != "ollama" and not config["api_key"]:
        raise HTTPException(400, f"No API key configured for {config['provider']}.")

    # Get or create conversation
    conversation_id = body.conversation_id
    if not conversation_id:
        conversation_id = new_id()
        ts = now_iso()
        with get_db() as conn:
            # Title is first ~50 chars of the message
            title = body.message[:50] + ("..." if len(body.message) > 50 else "")
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (conversation_id, title, ts, ts)
            )

    # Load conversation history
    history = []
    with get_db() as conn:
        rows = conn.execute(
            "SELECT role, content FROM chat_messages WHERE conversation_id = ? ORDER BY created_at",
            (conversation_id,)
        ).fetchall()
        history = [{"role": r["role"], "content": r["content"]} for r in rows]

    # Run agent
    try:
        result = agent_svc.run_agent(
            body.message,
            provider=config["provider"],
            model=config["model"],
            api_key=config["api_key"],
            conversation_history=history,
            active_block_id=body.active_block_id,
            base_url=config.get("ollama_base_url", "http://localhost:11434"),
        )
    except Exception as e:
        raise HTTPException(500, f"Agent error: {str(e)}")

    # Save messages
    ts = now_iso()
    with get_db() as conn:
        # Save user message
        conn.execute(
            "INSERT INTO chat_messages (id, conversation_id, role, content, created_at) VALUES (?, ?, 'user', ?, ?)",
            (new_id(), conversation_id, body.message, ts)
        )
        # Save assistant response
        conn.execute(
            "INSERT INTO chat_messages (id, conversation_id, role, content, tool_calls, created_at) VALUES (?, ?, 'assistant', ?, ?, ?)",
            (new_id(), conversation_id, result["response"],
             json.dumps(result["tool_calls_made"]), ts)
        )
        # Update conversation timestamp
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (ts, conversation_id))

    return {
        "conversation_id": conversation_id,
        "response": result["response"],
        "tool_calls_made": result["tool_calls_made"],
        "usage": result["usage"],
    }


# --- Agent Actions (one-shot) ---

@router.post("/action")
def agent_action(body: AgentAction):
    """Run a preset agent action (summarize, tag, analyze_all)."""
    config = settings_svc.get_llm_config()
    if not config["provider"]:
        raise HTTPException(400, "No LLM provider configured.")
    if config["provider"] != "ollama" and not config["api_key"]:
        raise HTTPException(400, f"No API key configured for {config['provider']}.")

    llm_kwargs = {
        "provider": config["provider"],
        "model": config["model"],
        "api_key": config["api_key"],
        "base_url": config.get("ollama_base_url", "http://localhost:11434"),
    }

    if body.action == "summarize":
        if not body.block_id:
            raise HTTPException(400, "block_id required for summarize action")
        return agent_svc.summarize_block(body.block_id, **llm_kwargs)

    elif body.action == "tag":
        if not body.block_id:
            raise HTTPException(400, "block_id required for tag action")
        return agent_svc.auto_tag_block(body.block_id, **llm_kwargs)

    elif body.action == "analyze_all":
        return agent_svc.analyze_all_blocks(limit=body.limit, **llm_kwargs)

    elif body.action == "topic_index":
        return agent_svc.generate_topic_index(**llm_kwargs)

    else:
        raise HTTPException(400, f"Unknown action: {body.action}")
