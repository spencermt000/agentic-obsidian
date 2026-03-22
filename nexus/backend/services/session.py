"""
Multi-agent session orchestrator.

Runs a roundtable discussion between multiple LLM agents about a block/topic.
Phases: diverge (independent analysis) → discuss (respond to each other) → converge (synthesize).
"""

from __future__ import annotations
import json
from ..database import get_db
from ..models import new_id, now_iso
from . import blocks as block_svc
from .agent import run_agent, _execute_tool, AGENT_TOOLS
from .llm import LLMMessage, chat


# --- Session persistence ---

def _ensure_tables():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                target_block_id TEXT,
                task TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                phase TEXT NOT NULL DEFAULT 'diverge',
                agents TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_turns (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                agent_name TEXT NOT NULL,
                phase TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                tool_calls TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_session_turns_session ON session_turns(session_id);
        """)


def create_session(*, target_block_id: str | None, task: str, agents: list[dict]) -> dict:
    """
    Create a new multi-agent session.

    agents: list of {name, provider, model, api_key, persona (optional)}
    Example: [
        {"name": "Claude", "provider": "anthropic", "model": "claude-sonnet-4-20250514", "api_key": "sk-..."},
        {"name": "GPT", "provider": "openai", "model": "gpt-4o", "api_key": "sk-..."}
    ]
    """
    _ensure_tables()
    session_id = new_id()
    ts = now_iso()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO sessions (id, target_block_id, task, agents, status, phase, created_at, updated_at) VALUES (?, ?, ?, ?, 'pending', 'diverge', ?, ?)",
            (session_id, target_block_id, task, json.dumps(agents), ts, ts)
        )
    return get_session(session_id)


def get_session(session_id: str) -> dict | None:
    _ensure_tables()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["agents"] = json.loads(d["agents"])
        turns = conn.execute(
            "SELECT * FROM session_turns WHERE session_id = ? ORDER BY created_at",
            (session_id,)
        ).fetchall()
        d["turns"] = []
        for t in turns:
            td = dict(t)
            td["tool_calls"] = json.loads(td["tool_calls"])
            d["turns"].append(td)
        return d


def list_sessions(limit: int = 20) -> list[dict]:
    _ensure_tables()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["agents"] = json.loads(d["agents"])
            result.append(d)
        return result


def _save_turn(session_id: str, agent_name: str, phase: str, content: str,
               tool_calls: list[dict] | None = None):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO session_turns (id, session_id, agent_name, phase, content, tool_calls, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (new_id(), session_id, agent_name, phase, content, json.dumps(tool_calls or []), now_iso())
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now_iso(), session_id))


def _update_session(session_id: str, **kwargs):
    with get_db() as conn:
        for key, value in kwargs.items():
            conn.execute(f"UPDATE sessions SET {key} = ?, updated_at = ? WHERE id = ?",
                         (value, now_iso(), session_id))


# --- Orchestration ---

def _get_block_context(block_id: str | None) -> str:
    """Get the target block's content for the agents."""
    if not block_id:
        return ""
    with get_db() as conn:
        block = block_svc.get_block(conn, block_id)
        if not block:
            return ""
        lines = [f"# {block['title']}", f"ID: {block['id']}"]
        if block.get("content"):
            lines.append(f"\n{block['content']}")
        return "\n".join(lines)


def _run_single_agent(agent_config: dict, system: str, user_message: str) -> dict:
    """Run a single agent turn with tool access."""
    return run_agent(
        user_message,
        provider=agent_config["provider"],
        model=agent_config.get("model", ""),
        api_key=agent_config.get("api_key", ""),
        base_url=agent_config.get("base_url", "http://localhost:11434"),
    )


def run_session(session_id: str) -> dict:
    """
    Run the full multi-agent session through all phases.
    Returns the updated session with all turns.
    """
    session = get_session(session_id)
    if not session:
        raise ValueError(f"Session not found: {session_id}")

    agents = session["agents"]
    task = session["task"]
    block_context = _get_block_context(session.get("target_block_id"))

    if len(agents) < 2:
        raise ValueError("Need at least 2 agents for a session")

    _update_session(session_id, status="running", phase="diverge")

    # ---- Phase 1: DIVERGE ----
    # Each agent independently analyzes the block/task
    diverge_results = {}

    for agent in agents:
        name = agent["name"]
        persona = agent.get("persona", f"You are {name}, an AI analyst.")

        prompt = f"""{persona}

You are participating in a multi-agent roundtable discussion. This is the DIVERGE phase — you are analyzing independently. The other agents have NOT seen your analysis yet.

## Task
{task}

{f"## Target Note{chr(10)}{block_context}" if block_context else ""}

Analyze this thoroughly. Use your tools to search the knowledge base for additional context. Be specific, cite note titles, and form a clear position. Other agents will read and respond to your analysis next."""

        result = _run_single_agent(agent, persona, prompt)
        diverge_results[name] = result["response"]
        _save_turn(session_id, name, "diverge", result["response"], result["tool_calls_made"])

    _update_session(session_id, phase="discuss")

    # ---- Phase 2: DISCUSS ----
    # Each agent reads the others' analyses and responds
    discuss_results = {}

    for agent in agents:
        name = agent["name"]
        persona = agent.get("persona", f"You are {name}, an AI analyst.")

        # Build the "other agents said" context
        others_said = []
        for other_name, analysis in diverge_results.items():
            if other_name != name:
                others_said.append(f"### {other_name}'s Analysis\n{analysis}")
        others_context = "\n\n".join(others_said)

        prompt = f"""{persona}

This is the DISCUSS phase of a multi-agent roundtable. You previously analyzed this task independently. Now you've seen what the other agents said.

## Task
{task}

## Your Earlier Analysis
{diverge_results[name]}

## Other Agents' Analyses
{others_context}

Now respond:
1. What do you agree with from the other agents?
2. What do you disagree with or think is missing?
3. What new insights emerged from seeing their perspectives?
4. What specific changes or actions would you recommend?

Use your tools to look up anything the other agents mentioned that you want to verify."""

        result = _run_single_agent(agent, persona, prompt)
        discuss_results[name] = result["response"]
        _save_turn(session_id, name, "discuss", result["response"], result["tool_calls_made"])

    _update_session(session_id, phase="converge")

    # ---- Phase 3: CONVERGE ----
    # First agent synthesizes all discussion into a final recommendation
    synthesizer = agents[0]
    synth_name = synthesizer["name"]

    all_discussion = []
    for agent in agents:
        name = agent["name"]
        all_discussion.append(f"### {name} — Diverge\n{diverge_results[name]}")
        all_discussion.append(f"### {name} — Discuss\n{discuss_results[name]}")
    full_discussion = "\n\n".join(all_discussion)

    converge_prompt = f"""You are the synthesizer for this multi-agent roundtable. You've seen all the analyses and discussion.

## Task
{task}

{f"## Target Note{chr(10)}{block_context}" if block_context else ""}

## Full Discussion
{full_discussion}

Now synthesize everything into a final recommendation:

1. **Consensus**: What did all agents agree on?
2. **Key Insights**: What were the most valuable unique perspectives?
3. **Recommended Actions**: Concrete, specific changes or decisions. If this is about editing a note, provide the exact proposed content.
4. **Open Questions**: Anything that wasn't resolved.

Be decisive. The user wants a clear outcome, not more discussion."""

    result = _run_single_agent(synthesizer, "You are a synthesis agent.", converge_prompt)
    _save_turn(session_id, f"{synth_name} (synthesizer)", "converge", result["response"], result["tool_calls_made"])

    _update_session(session_id, status="completed", phase="converge")

    return get_session(session_id)
