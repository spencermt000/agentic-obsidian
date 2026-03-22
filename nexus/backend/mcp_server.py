"""
Nexus MCP Server — exposes the knowledge base to AI agents.

Run with: python -m nexus.backend.mcp_server
Or configure in your MCP client (Claude Code, Cursor, etc.):

{
    "mcpServers": {
        "nexus": {
            "command": "python",
            "args": ["-m", "nexus.backend.mcp_server"],
            "cwd": "/path/to/agentic-obsidian"
        }
    }
}
"""

from mcp.server.fastmcp import FastMCP

from .database import get_db, init_db
from .services import blocks as block_svc
from .services import search as search_svc
from .services import graph as graph_svc
from .services import context as context_svc
from .services import metadata as meta_svc
from .services import events as event_svc
from .services import proposals as proposal_svc
from .services import edges as edge_svc

# Initialize the database on import
init_db()

mcp = FastMCP("Nexus Knowledge Base")


# --- Read Tools ---

@mcp.tool()
def nexus_search(query: str, limit: int = 10) -> str:
    """Full-text search across all blocks in the knowledge base.

    Returns blocks matching the query with title, type, and a text snippet
    showing where the match was found.
    """
    with get_db() as conn:
        results = search_svc.search_blocks(conn, query, limit=limit)
    if not results:
        return "No results found."
    lines = []
    for r in results:
        lines.append(f"- **{r['title']}** (id: {r['id']}, type: {r['block_type']})")
        if r.get('snippet'):
            lines.append(f"  > {r['snippet']}")
    return "\n".join(lines)


@mcp.tool()
def nexus_read_block(block_id: str) -> str:
    """Read a block's full content, edges, and metadata by its ID.

    Returns the block title, content (markdown), all edges (incoming and outgoing),
    and any metadata annotations.
    """
    with get_db() as conn:
        block = block_svc.get_block(conn, block_id)
    if not block:
        return f"Block not found: {block_id}"
    return _format_block(block)


@mcp.tool()
def nexus_read_block_by_title(title: str) -> str:
    """Read a block by its title (case-insensitive match).

    Returns the block title, content (markdown), all edges, and metadata.
    Useful when you know the note's name but not its ID.
    """
    with get_db() as conn:
        block = block_svc.get_block_by_title(conn, title)
    if not block:
        return f"No block found with title: {title}"
    return _format_block(block)


@mcp.tool()
def nexus_list_blocks(block_type: str = "", limit: int = 20, offset: int = 0) -> str:
    """List blocks in the knowledge base.

    Args:
        block_type: Filter by type ('note', 'daily', etc.). Empty string for all types.
        limit: Maximum number of blocks to return (default 20, max 200).
        offset: Pagination offset.

    Returns a list of block titles, IDs, types, and last-updated timestamps.
    """
    with get_db() as conn:
        blocks = block_svc.list_blocks(
            conn,
            block_type=block_type or None,
            limit=min(limit, 200),
            offset=offset,
        )
    if not blocks:
        return "No blocks found."
    lines = []
    for b in blocks:
        lines.append(f"- **{b['title'] or '(untitled)'}** (id: {b['id']}, type: {b['block_type']}, updated: {b['updated_at']})")
    return "\n".join(lines)


@mcp.tool()
def nexus_local_graph(block_id: str, depth: int = 2) -> str:
    """Get the local graph neighborhood around a specific block.

    Traverses up to `depth` hops from the given block, returning all connected
    blocks and the edges between them. Useful for understanding how a concept
    relates to other notes in the knowledge base.

    Args:
        block_id: The ID of the center block.
        depth: How many hops to traverse (1-5, default 2).
    """
    depth = max(1, min(depth, 5))
    with get_db() as conn:
        graph = graph_svc.get_local_graph(conn, block_id, depth)
    if not graph["nodes"]:
        return f"No graph data found for block: {block_id}"
    lines = [f"Local graph ({len(graph['nodes'])} nodes, {len(graph['edges'])} edges):"]
    lines.append("\nNodes:")
    for n in graph["nodes"]:
        lines.append(f"  - {n['title'] or '(untitled)'} (id: {n['id']}, type: {n['type']}, connections: {n['connections']})")
    lines.append("\nEdges:")
    for e in graph["edges"]:
        lines.append(f"  - {e['source']} --[{e['type']}]--> {e['target']}")
    return "\n".join(lines)


@mcp.tool()
def nexus_find_path(from_id: str, to_id: str) -> str:
    """Find the shortest path between two blocks in the knowledge graph.

    Useful for understanding how two concepts are connected through intermediate notes.

    Args:
        from_id: The ID of the starting block.
        to_id: The ID of the destination block.
    """
    with get_db() as conn:
        path = graph_svc.find_path(conn, from_id, to_id)
    if path is None:
        return f"No path found between {from_id} and {to_id}"
    steps = " -> ".join(f"{p['title'] or '(untitled)'} ({p['id']})" for p in path)
    return f"Path ({len(path)} hops): {steps}"


# --- Context Compilation ---

@mcp.tool()
def nexus_assemble_context(task: str, token_budget: int = 8000,
                           focus_block_ids: list[str] = []) -> str:
    """Assemble a relevant context package from the knowledge base for a task.

    This is the primary tool for getting useful context. Given a natural language
    description of what you're working on, it searches the knowledge base,
    traverses the graph to find related notes, scores everything by relevance,
    and returns the most useful content within your token budget.

    Args:
        task: Natural language description of the task you need context for.
        token_budget: Maximum tokens for the assembled context (default 8000).
        focus_block_ids: Optional list of block IDs to always include.
    """
    with get_db() as conn:
        result = context_svc.assemble_context(
            conn, task,
            token_budget=token_budget,
            focus_block_ids=focus_block_ids,
        )

    if not result["blocks"]:
        return f"No relevant context found for: {task}"

    lines = [
        f"Context for: {task}",
        f"({result['stats']['blocks_included']} blocks, ~{result['total_tokens']} tokens, "
        f"{result['stats']['seeds_found']} seeds, {result['stats']['candidates_expanded']} candidates)\n",
    ]

    for b in result["blocks"]:
        lines.append(f"## {b['title'] or '(untitled)'} (score: {b['relevance_score']}, zoom: {b['zoom_level']})")
        lines.append(f"ID: {b['block_id']}")
        if b["content"]:
            lines.append(f"\n{b['content']}\n")
        lines.append("---")

    return "\n".join(lines)


# --- Annotation Tools (direct write, no approval needed) ---

@mcp.tool()
def nexus_annotate(block_id: str, key: str, value: str) -> str:
    """Set a metadata annotation on a block.

    Use this to store structured data on blocks without modifying their content.
    Common keys use the 'agent:' prefix convention:
      - agent:tags (JSON array of strings)
      - agent:importance (float 0-1)
      - agent:last_analyzed (ISO timestamp)

    For summaries, prefer nexus_summarize_block instead.

    Args:
        block_id: The ID of the block to annotate.
        key: The metadata key (e.g., 'agent:tags').
        value: The metadata value (string; use JSON for structured data).
    """
    with get_db() as conn:
        block = conn.execute("SELECT id FROM blocks WHERE id = ? AND archived = 0", (block_id,)).fetchone()
        if not block:
            return f"Block not found: {block_id}"
        meta_svc.set_metadata(conn, block_id, key, value, actor="agent")
    return f"Set {key} = {value} on block {block_id}"


@mcp.tool()
def nexus_summarize_block(block_id: str, oneliner: str, paragraph: str, full: str = "") -> str:
    """Write multi-zoom summaries for a block.

    Stores up to three levels of summary as metadata, used by the context
    compiler to fit more blocks within a token budget.

    Args:
        block_id: The ID of the block to summarize.
        oneliner: A one-line summary, under 100 characters.
        paragraph: A paragraph-length summary, under 500 characters.
        full: Optional full summary, under 2000 characters.
    """
    with get_db() as conn:
        block = conn.execute("SELECT id FROM blocks WHERE id = ? AND archived = 0", (block_id,)).fetchone()
        if not block:
            return f"Block not found: {block_id}"
        meta_svc.set_metadata(conn, block_id, "agent:summary:oneliner", oneliner, actor="agent")
        meta_svc.set_metadata(conn, block_id, "agent:summary:paragraph", paragraph, actor="agent")
        if full:
            meta_svc.set_metadata(conn, block_id, "agent:summary:full", full, actor="agent")
    summaries = ["oneliner", "paragraph"]
    if full:
        summaries.append("full")
    return f"Saved {', '.join(summaries)} summaries for block {block_id}"


# --- Write Tools (via proposal queue) ---

@mcp.tool()
def nexus_create_block(title: str, content: str = "", block_type: str = "note",
                       reason: str = "") -> str:
    """Propose creating a new block in the knowledge base.

    This goes through an approval queue — the human owner reviews and
    approves or rejects the proposal before it takes effect.

    Args:
        title: The title for the new block.
        content: Markdown content for the block (optional).
        block_type: Block type — 'note', 'daily', etc. (default 'note').
        reason: Why you're proposing this block (helps the reviewer).
    """
    with get_db() as conn:
        proposal = proposal_svc.create_proposal(
            conn, proposal_type="create_block", target_block_id=None,
            actor="agent", payload={"title": title, "content": content, "block_type": block_type},
            reason=reason,
        )
    return f"Proposal created (id: {proposal['id']}). Awaiting approval to create block: {title}"


@mcp.tool()
def nexus_update_block(block_id: str, title: str = "", content: str = "",
                       reason: str = "") -> str:
    """Propose updating an existing block's content or title.

    This goes through an approval queue — the human owner reviews and
    approves or rejects the change before it takes effect.

    Args:
        block_id: The ID of the block to update.
        title: New title (empty to leave unchanged).
        content: New content (empty to leave unchanged).
        reason: Why you're proposing this change (helps the reviewer).
    """
    with get_db() as conn:
        block = conn.execute("SELECT id, title FROM blocks WHERE id = ? AND archived = 0",
                             (block_id,)).fetchone()
        if not block:
            return f"Block not found: {block_id}"
        payload = {}
        if title:
            payload["title"] = title
        if content:
            payload["content"] = content
        if not payload:
            return "No changes specified."
        proposal = proposal_svc.create_proposal(
            conn, proposal_type="update_block", target_block_id=block_id,
            actor="agent", payload=payload, reason=reason,
        )
    return f"Proposal created (id: {proposal['id']}). Awaiting approval to update block: {block['title']}"


@mcp.tool()
def nexus_create_edge(source_id: str, target_id: str, edge_type: str = "link",
                      reason: str = "") -> str:
    """Create a typed edge between two blocks.

    For 'reference' and 'related' edge types, the edge is created directly.
    For 'link' and 'parent' types, this goes through the approval queue since
    these affect the visible graph structure.

    Args:
        source_id: The ID of the source block.
        target_id: The ID of the target block.
        edge_type: Type of relationship — 'link', 'reference', 'parent', 'related'.
        reason: Why you're creating this edge (helps the reviewer if approval is needed).
    """
    # Low-stakes edge types are direct writes
    if edge_type in ("reference", "related"):
        with get_db() as conn:
            edge = edge_svc.create_edge(conn, source_id=source_id,
                                        target_id=target_id, edge_type=edge_type)
            if not edge:
                return "Edge already exists or invalid block reference."
        return f"Created {edge_type} edge: {source_id} -> {target_id}"

    # link/parent types go through approval
    with get_db() as conn:
        proposal = proposal_svc.create_proposal(
            conn, proposal_type="create_edge", target_block_id=source_id,
            actor="agent",
            payload={"source_id": source_id, "target_id": target_id, "edge_type": edge_type},
            reason=reason,
        )
    return f"Proposal created (id: {proposal['id']}). Awaiting approval to create {edge_type} edge."


@mcp.tool()
def nexus_list_proposals(status: str = "pending", limit: int = 20) -> str:
    """List proposals in the approval queue.

    Args:
        status: Filter by status — 'pending', 'approved', 'rejected'. Default 'pending'.
        limit: Maximum number of proposals to return.
    """
    with get_db() as conn:
        proposals = proposal_svc.list_proposals(conn, status=status or None, limit=limit)
    if not proposals:
        return f"No {status} proposals found."
    lines = []
    for p in proposals:
        target = f" on block {p['target_block_id']}" if p['target_block_id'] else ""
        lines.append(f"- **{p['proposal_type']}**{target} (id: {p['id']}, by: {p['actor']}, {p['created_at']})")
        if p.get("reason"):
            lines.append(f"  Reason: {p['reason']}")
    return "\n".join(lines)


# --- Event Log ---

@mcp.tool()
def nexus_recent_changes(since: str = "", actor: str = "", limit: int = 20) -> str:
    """Get recent changes to the knowledge base.

    Returns a chronological list of events (block created/updated/archived,
    edges created/deleted, metadata changes).

    Args:
        since: ISO 8601 timestamp to filter events after. Empty for all recent.
        actor: Filter by actor (e.g., 'user', 'agent'). Empty for all actors.
        limit: Maximum number of events to return (default 20).
    """
    with get_db() as conn:
        events = event_svc.list_events(
            conn, since=since or None, actor=actor or None, limit=limit
        )
    if not events:
        return "No recent changes found."
    lines = []
    for e in events:
        lines.append(f"- [{e['created_at']}] **{e['event_type']}** on {e['entity_type']} {e['entity_id']} (by {e['actor']})")
    return "\n".join(lines)


# --- Helpers ---

def _format_block(block: dict) -> str:
    """Format a block dict into a readable string for the agent."""
    lines = [
        f"# {block['title'] or '(untitled)'}",
        f"ID: {block['id']}",
        f"Type: {block['block_type']}",
        f"Created: {block['created_at']}",
        f"Updated: {block['updated_at']}",
    ]

    if block.get("content"):
        lines.append(f"\n## Content\n{block['content']}")

    if block.get("edges"):
        lines.append("\n## Edges")
        for e in block["edges"]:
            direction = "outgoing" if e["source_id"] == block["id"] else "incoming"
            other_id = e["target_id"] if direction == "outgoing" else e["source_id"]
            lines.append(f"  - [{direction}] --[{e['edge_type']}]--> {other_id}")

    if block.get("metadata"):
        lines.append("\n## Metadata")
        for m in block["metadata"]:
            lines.append(f"  - {m['key']}: {m['value']}")

    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run(transport="stdio")
