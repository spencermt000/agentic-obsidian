"""
Agent service — LLM-powered agent loop that operates on the knowledge base.

The agent has access to a subset of Nexus tools and can:
- Search and read blocks
- Assemble context for tasks
- Write annotations and summaries
- Propose content changes
"""

from __future__ import annotations
import sqlite3
from .llm import LLMMessage, LLMResponse, ToolCall, chat
from . import blocks as block_svc
from . import search as search_svc
from . import metadata as meta_svc
from . import context as context_svc
from . import graph as graph_svc
from ..database import get_db

MAX_TOOL_ROUNDS = 10

SYSTEM_PROMPT = """You are an AI assistant integrated into Nexus, a personal knowledge base. You have access to tools that let you search, read, and annotate notes in the user's knowledge graph.

## How to find information (multi-hop retrieval)

Do NOT answer from a single search. Follow this process:

1. **Start broad**: Use `search` (keyword) and `semantic_search` (conceptual) with different phrasings of the question. These find different things — use both.
2. **Read the top hits**: Use `read_block` on the most relevant results. Look for wikilinks ([[...]]) in the content — these point to related notes.
3. **Follow the graph**: Use `local_graph` on the best match to see what it connects to. Read promising neighbors.
4. **Assemble context**: If the question is complex, use `assemble_context` to pull a scored, ranked package of relevant notes.
5. **Chase references**: If a note mentions another concept or note you haven't read yet, search for it. Go 2-3 hops deep when needed.

The goal is to build a complete picture before answering, not just return the first hit.

## When answering questions
- Cite specific notes by title when referencing information
- If you found conflicting information across notes, flag it
- If the knowledge base doesn't contain relevant information, say so clearly

## When summarizing, tagging, or analyzing notes
- Read the full content first
- Use the annotation tools to write results directly to the knowledge base
- For tags, use JSON arrays: `["tag1", "tag2"]`
- For importance, use a float 0-1 based on how central the note is

## Context
The knowledge base contains interconnected notes with wikilinks ([[Title]]) forming a graph. Notes may reference each other, and the graph structure encodes meaningful relationships."""

# --- Tool definitions (what the LLM sees) ---

AGENT_TOOLS = [
    {
        "name": "search",
        "description": "Full-text search across all notes in the knowledge base. Returns matching titles and snippets.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "limit": {"type": "integer", "description": "Max results (default 10)", "default": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_block",
        "description": "Read a note's full content, edges, and metadata by its ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "block_id": {"type": "string", "description": "The block ID to read"},
            },
            "required": ["block_id"],
        },
    },
    {
        "name": "read_block_by_title",
        "description": "Read a note by its title (case-insensitive).",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "The note title to look up"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_blocks",
        "description": "List notes in the knowledge base, ordered by most recently updated.",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max results (default 20)", "default": 20},
            },
        },
    },
    {
        "name": "assemble_context",
        "description": "Assemble relevant context from the knowledge base for a given task or question. Uses full-text search + graph traversal to find the most relevant notes.",
        "parameters": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "Description of the task or question to find context for"},
                "token_budget": {"type": "integer", "description": "Max tokens of context to return (default 6000)", "default": 6000},
            },
            "required": ["task"],
        },
    },
    {
        "name": "annotate",
        "description": "Set a metadata annotation on a note. Use for tags, importance scores, etc.",
        "parameters": {
            "type": "object",
            "properties": {
                "block_id": {"type": "string", "description": "The block ID to annotate"},
                "key": {"type": "string", "description": "Metadata key (e.g., 'agent:tags', 'agent:importance')"},
                "value": {"type": "string", "description": "Metadata value"},
            },
            "required": ["block_id", "key", "value"],
        },
    },
    {
        "name": "summarize",
        "description": "Write multi-zoom summaries for a note. These summaries are stored as metadata and used by the context compiler.",
        "parameters": {
            "type": "object",
            "properties": {
                "block_id": {"type": "string", "description": "The block ID to summarize"},
                "oneliner": {"type": "string", "description": "One-line summary, under 100 characters"},
                "paragraph": {"type": "string", "description": "Paragraph summary, under 500 characters"},
                "full": {"type": "string", "description": "Full summary, under 2000 characters (optional)"},
            },
            "required": ["block_id", "oneliner", "paragraph"],
        },
    },
    {
        "name": "local_graph",
        "description": "Get the local graph neighborhood around a note, showing connected notes and edges.",
        "parameters": {
            "type": "object",
            "properties": {
                "block_id": {"type": "string", "description": "Center block ID"},
                "depth": {"type": "integer", "description": "Hops to traverse (1-5, default 2)", "default": 2},
            },
            "required": ["block_id"],
        },
    },
    {
        "name": "semantic_search",
        "description": "Search notes by meaning/concept similarity rather than exact keywords. Use this when keyword search misses relevant results, or when looking for notes about a concept that might use different terminology.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural language description of what you're looking for"},
                "limit": {"type": "integer", "description": "Max results (default 10)", "default": 10},
            },
            "required": ["query"],
        },
    },
]


def _execute_tool(tool_name: str, args: dict) -> str:
    """Execute a tool call against the knowledge base. Returns the result as a string."""
    with get_db() as conn:
        if tool_name == "search":
            results = search_svc.search_blocks(conn, args["query"], limit=args.get("limit", 10))
            if not results:
                return "No results found."
            lines = []
            for r in results:
                lines.append(f"- {r['title']} (id: {r['id']}, type: {r['block_type']})")
                if r.get("snippet"):
                    lines.append(f"  > {r['snippet']}")
            return "\n".join(lines)

        elif tool_name == "semantic_search":
            from .embeddings import semantic_search
            results = semantic_search(args["query"], limit=args.get("limit", 10))
            if not results:
                return "No semantically similar notes found."
            lines = []
            for r in results:
                lines.append(f"- {r['title']} (id: {r['block_id']}, similarity: {r['similarity_score']})")
            return "\n".join(lines)

        elif tool_name == "read_block":
            block = block_svc.get_block(conn, args["block_id"])
            if not block:
                return f"Block not found: {args['block_id']}"
            return _format_block(block)

        elif tool_name == "read_block_by_title":
            block = block_svc.get_block_by_title(conn, args["title"])
            if not block:
                return f"No block found with title: {args['title']}"
            return _format_block(block)

        elif tool_name == "list_blocks":
            blocks = block_svc.list_blocks(conn, limit=args.get("limit", 20))
            if not blocks:
                return "No blocks found."
            return "\n".join(
                f"- {b['title'] or '(untitled)'} (id: {b['id']}, updated: {b['updated_at']})"
                for b in blocks
            )

        elif tool_name == "assemble_context":
            result = context_svc.assemble_context(
                conn, args["task"], token_budget=args.get("token_budget", 6000)
            )
            if not result["blocks"]:
                return f"No relevant context found for: {args['task']}"
            lines = [f"Found {result['stats']['blocks_included']} relevant blocks:"]
            for b in result["blocks"]:
                lines.append(f"\n## {b['title']} (score: {b['relevance_score']})")
                if b["content"]:
                    lines.append(b["content"])
            return "\n".join(lines)

        elif tool_name == "annotate":
            meta_svc.set_metadata(conn, args["block_id"], args["key"], args["value"], actor="agent")
            return f"Set {args['key']} = {args['value']} on block {args['block_id']}"

        elif tool_name == "summarize":
            meta_svc.set_metadata(conn, args["block_id"], "agent:summary:oneliner", args["oneliner"], actor="agent")
            meta_svc.set_metadata(conn, args["block_id"], "agent:summary:paragraph", args["paragraph"], actor="agent")
            if args.get("full"):
                meta_svc.set_metadata(conn, args["block_id"], "agent:summary:full", args["full"], actor="agent")
            return f"Saved summaries for block {args['block_id']}"

        elif tool_name == "local_graph":
            graph = graph_svc.get_local_graph(conn, args["block_id"], depth=args.get("depth", 2))
            if not graph["nodes"]:
                return f"No graph data for block: {args['block_id']}"
            lines = [f"Local graph ({len(graph['nodes'])} nodes, {len(graph['edges'])} edges):"]
            for n in graph["nodes"]:
                lines.append(f"  - {n['title']} (id: {n['id']}, connections: {n['connections']})")
            return "\n".join(lines)

        else:
            return f"Unknown tool: {tool_name}"


def _format_block(block: dict) -> str:
    """Format a block for the LLM."""
    lines = [
        f"# {block['title'] or '(untitled)'}",
        f"ID: {block['id']} | Type: {block['block_type']} | Updated: {block['updated_at']}",
    ]
    if block.get("content"):
        lines.append(f"\n{block['content']}")
    if block.get("edges"):
        lines.append(f"\nEdges: {len(block['edges'])} connections")
    if block.get("metadata"):
        for m in block["metadata"]:
            lines.append(f"  {m['key']}: {m['value']}")
    return "\n".join(lines)


def run_agent(user_message: str, *, provider: str, model: str = "",
              api_key: str = "", conversation_history: list[dict] | None = None,
              active_block_id: str | None = None, **kwargs) -> dict:
    """
    Run the agent loop: send user message, handle tool calls, return final response.

    Args:
        user_message: The user's message
        provider: LLM provider name
        model: Model name (uses default if empty)
        api_key: API key for the provider
        conversation_history: Prior messages in [{role, content}] format
        active_block_id: Currently open block ID (for context)

    Returns:
        {
            "response": str,  # Final assistant text
            "tool_calls_made": list[dict],  # Record of tools used
            "usage": dict,  # Token usage
        }
    """
    # Build message history
    messages: list[LLMMessage] = []

    # Add conversation history
    if conversation_history:
        for msg in conversation_history:
            messages.append(LLMMessage(role=msg["role"], content=msg["content"]))

    # Build dynamic system context
    system = SYSTEM_PROMPT

    # Inject topic index if available (gives the agent a map of the KB)
    with get_db() as conn:
        topic_row = conn.execute(
            "SELECT value FROM metadata WHERE key = 'agent:topic_index' LIMIT 1"
        ).fetchone()
        if topic_row:
            system += f"\n\n## Knowledge Base Topic Map\n{topic_row['value']}"

    # Inject active block context if available
    context_prefix = ""
    if active_block_id:
        with get_db() as conn:
            block = block_svc.get_block(conn, active_block_id)
            if block:
                context_prefix = f"[Currently viewing note: \"{block['title']}\" (id: {active_block_id})]\n\n"

    messages.append(LLMMessage(role="user", content=context_prefix + user_message))

    # Agent loop
    all_tool_calls = []
    total_usage = {"input_tokens": 0, "output_tokens": 0}

    for _ in range(MAX_TOOL_ROUNDS):
        response = chat(
            messages, provider=provider, model=model, api_key=api_key,
            tools=AGENT_TOOLS, system=system, **kwargs,
        )

        # Accumulate usage
        for k in total_usage:
            total_usage[k] += response.usage.get(k, 0)

        if not response.tool_calls:
            # Done — return final text
            return {
                "response": response.content,
                "tool_calls_made": all_tool_calls,
                "usage": total_usage,
            }

        # Process tool calls
        assistant_msg = LLMMessage(
            role="assistant", content=response.content, tool_calls=response.tool_calls,
        )
        messages.append(assistant_msg)

        for tc in response.tool_calls:
            result = _execute_tool(tc.name, tc.arguments)
            all_tool_calls.append({
                "tool": tc.name, "arguments": tc.arguments,
                "result_preview": result[:200] + "..." if len(result) > 200 else result,
            })
            messages.append(LLMMessage(role="tool", content=result, tool_call_id=tc.id))

    # Hit max rounds — return whatever we have
    return {
        "response": response.content or "I ran out of steps while processing your request.",
        "tool_calls_made": all_tool_calls,
        "usage": total_usage,
    }


# --- Preset actions ---

def summarize_block(block_id: str, *, provider: str, model: str = "",
                    api_key: str = "", **kwargs) -> dict:
    """Auto-summarize a specific block."""
    return run_agent(
        f"Read the note with id '{block_id}' and write multi-zoom summaries for it using the summarize tool. "
        f"Also generate relevant tags using the annotate tool with key 'agent:tags' (JSON array of strings).",
        provider=provider, model=model, api_key=api_key, **kwargs,
    )


def auto_tag_block(block_id: str, *, provider: str, model: str = "",
                   api_key: str = "", **kwargs) -> dict:
    """Auto-tag a block and score its importance."""
    return run_agent(
        f"Read the note with id '{block_id}'. Then:\n"
        f"1. Generate relevant tags and save them with annotate (key: 'agent:tags', value: JSON array of strings)\n"
        f"2. Score its importance from 0 to 1 based on how central/useful it seems and save with annotate (key: 'agent:importance')\n"
        f"3. Look at its local graph to find if there are any related notes it should link to",
        provider=provider, model=model, api_key=api_key, **kwargs,
    )


def analyze_all_blocks(*, provider: str, model: str = "",
                       api_key: str = "", limit: int = 20, **kwargs) -> list[dict]:
    """Auto-summarize and tag multiple blocks."""
    results = []
    with get_db() as conn:
        blocks = block_svc.list_blocks(conn, limit=limit)

    for block in blocks:
        if not block.get("content"):
            continue
        result = summarize_block(
            block["id"], provider=provider, model=model, api_key=api_key, **kwargs,
        )
        results.append({"block_id": block["id"], "title": block["title"], **result})

    return results


def generate_topic_index(*, provider: str, model: str = "",
                         api_key: str = "", **kwargs) -> dict:
    """Generate a topic index / knowledge map of the entire knowledge base.

    The agent scans all blocks and creates a special 'Topic Index' block
    that maps out the major themes, clusters, and how they connect.
    This block is used by agents as a starting point for navigation.
    """
    # Gather a snapshot of the KB for the agent
    with get_db() as conn:
        blocks = block_svc.list_blocks(conn, limit=200)

    if not blocks:
        return {"response": "No blocks to index.", "tool_calls_made": [], "usage": {}}

    # Build a compact inventory for the prompt
    inventory_lines = []
    for b in blocks:
        content_preview = (b.get("content") or "")[:150].replace("\n", " ")
        inventory_lines.append(f"- \"{b['title']}\" (id: {b['id']}): {content_preview}")
    inventory = "\n".join(inventory_lines)

    prompt = f"""I need you to create a Topic Index for this knowledge base. Here are all the notes:

{inventory}

Your task:
1. First, use the list_blocks and read_block tools to examine any notes that need more context
2. Identify the major topics/themes/clusters across these notes
3. For each cluster, list which notes belong to it and a brief description of what the cluster covers
4. Note any connections between clusters (e.g., "Auth cluster connects to API cluster via session management")
5. Identify orphan notes that don't fit any cluster
6. Finally, use the annotate tool to save the topic index. Save it on the first block with:
   - key: 'agent:topic_index'
   - value: A JSON object with this structure: {{"clusters": [{{"name": "...", "description": "...", "block_ids": ["..."]}}], "connections": ["..."], "orphans": ["..."]}}

Also write a human-readable version as a summary — use the summarize tool on the first block to capture it.

Be thorough but concise."""

    return run_agent(
        prompt, provider=provider, model=model, api_key=api_key, **kwargs,
    )
