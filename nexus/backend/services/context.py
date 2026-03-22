"""
Context Compiler — assembles relevant context from the knowledge graph for a given task.

Algorithm:
1. Seed Selection — FTS5 search on task description, top N results
2. Graph Expansion — Weighted BFS from seeds with per-edge-type decay
3. Scoring — Blend text relevance, graph proximity, recency, importance
4. Token Budgeting — Greedy packing with multi-zoom summary fallback
"""

import math
import sqlite3
from collections import defaultdict
from datetime import datetime


# Edge type decay factors — lower = more relevant when traversing
EDGE_DECAY = {
    "parent": 0.4,
    "link": 0.6,
    "reference": 0.7,
    "related": 0.8,
}
DEFAULT_EDGE_DECAY = 0.7

# Scoring weights
WEIGHT_TEXT = 0.5
WEIGHT_GRAPH = 0.3
WEIGHT_RECENCY = 0.1
WEIGHT_IMPORTANCE = 0.1

# Token estimation: words * factor
TOKENS_PER_WORD = 1.3

# How many top blocks get full content regardless
FULL_CONTENT_TOP_N = 3


def estimate_tokens(text: str) -> int:
    """Rough token estimate from text."""
    if not text:
        return 0
    return int(len(text.split()) * TOKENS_PER_WORD)


def _recency_score(updated_at: str) -> float:
    """Exponential decay over 30 days. Returns 0-1."""
    try:
        updated = datetime.fromisoformat(updated_at.rstrip("Z"))
        days_ago = (datetime.utcnow() - updated).total_seconds() / 86400
        return math.exp(-days_ago / 30)
    except (ValueError, TypeError):
        return 0.5


def _get_importance(conn: sqlite3.Connection, block_id: str) -> float:
    """Get agent:importance metadata, default 0.5."""
    row = conn.execute(
        "SELECT value FROM metadata WHERE block_id = ? AND key = 'agent:importance'",
        (block_id,)
    ).fetchone()
    if row:
        try:
            return float(row["value"])
        except (ValueError, TypeError):
            pass
    return 0.5


def _get_summary(conn: sqlite3.Connection, block_id: str, zoom: str) -> str | None:
    """Get a multi-zoom summary. zoom: 'oneliner', 'paragraph', 'full'."""
    row = conn.execute(
        "SELECT value FROM metadata WHERE block_id = ? AND key = ?",
        (block_id, f"agent:summary:{zoom}")
    ).fetchone()
    return row["value"] if row else None


def _seed_selection(conn: sqlite3.Connection, task: str, max_seeds: int = 20) -> dict[str, float]:
    """Stage 1: Find seed blocks via hybrid search (FTS5 + semantic embeddings).
    Returns {block_id: normalized_score}."""
    try:
        from .embeddings import hybrid_search
        results = hybrid_search(task, limit=max_seeds)
        if results:
            return {r["block_id"]: r["combined_score"] for r in results}
    except Exception:
        pass  # Fall through to FTS-only if embeddings aren't available

    # Fallback: FTS5-only search
    safe_query = task.replace('"', '""')
    rows = conn.execute("""
        SELECT b.id, rank
        FROM blocks_fts
        JOIN blocks b ON b.rowid = blocks_fts.rowid
        WHERE blocks_fts MATCH ? AND b.archived = 0
        ORDER BY rank
        LIMIT ?
    """, (safe_query, max_seeds)).fetchall()

    if not rows:
        words = [w.strip() for w in task.split() if len(w.strip()) > 2]
        if words:
            or_query = " OR ".join(f'"{w}"' for w in words[:10])
            rows = conn.execute("""
                SELECT b.id, rank
                FROM blocks_fts
                JOIN blocks b ON b.rowid = blocks_fts.rowid
                WHERE blocks_fts MATCH ? AND b.archived = 0
                ORDER BY rank
                LIMIT ?
            """, (or_query, max_seeds)).fetchall()

    if not rows:
        return {}

    ranks = [abs(r["rank"]) for r in rows]
    max_rank = max(ranks) if ranks else 1
    seeds = {}
    for r, rank_abs in zip(rows, ranks):
        seeds[r["id"]] = 1.0 - (rank_abs / (max_rank + 0.001))

    return seeds


def _graph_expansion(conn: sqlite3.Connection, seeds: dict[str, float],
                     max_depth: int = 3) -> dict[str, float]:
    """Stage 2: Weighted BFS from seeds. Returns {block_id: max_graph_proximity_score}."""
    graph_scores: dict[str, float] = {}
    queue: list[tuple[str, float, int]] = []  # (block_id, score, depth)

    for block_id, seed_score in seeds.items():
        queue.append((block_id, seed_score, 0))
        graph_scores[block_id] = seed_score

    visited_at_depth: dict[str, int] = {}

    while queue:
        current_id, current_score, depth = queue.pop(0)

        if depth > max_depth:
            continue

        # Skip if we've already visited at a shallower depth
        if current_id in visited_at_depth and visited_at_depth[current_id] <= depth:
            continue
        visited_at_depth[current_id] = depth

        # Update max score for this block
        graph_scores[current_id] = max(graph_scores.get(current_id, 0), current_score)

        if depth == max_depth:
            continue

        # Get neighbors
        edges = conn.execute(
            "SELECT source_id, target_id, edge_type FROM edges WHERE source_id = ? OR target_id = ?",
            (current_id, current_id)
        ).fetchall()

        for edge in edges:
            neighbor_id = edge["target_id"] if edge["source_id"] == current_id else edge["source_id"]

            # Check block exists and isn't archived
            exists = conn.execute(
                "SELECT 1 FROM blocks WHERE id = ? AND archived = 0",
                (neighbor_id,)
            ).fetchone()
            if not exists:
                continue

            decay = EDGE_DECAY.get(edge["edge_type"], DEFAULT_EDGE_DECAY)
            neighbor_score = current_score * (1 - decay)

            # Only enqueue if this path gives a better score
            if neighbor_score > graph_scores.get(neighbor_id, 0):
                queue.append((neighbor_id, neighbor_score, depth + 1))

    return graph_scores


def _compute_final_scores(conn: sqlite3.Connection, text_scores: dict[str, float],
                          graph_scores: dict[str, float]) -> list[tuple[str, float]]:
    """Stage 3: Compute final relevance score per block. Returns sorted list of (block_id, score)."""
    all_block_ids = set(text_scores.keys()) | set(graph_scores.keys())

    scored = []
    for block_id in all_block_ids:
        # Fetch block for recency
        row = conn.execute("SELECT updated_at FROM blocks WHERE id = ?", (block_id,)).fetchone()
        if not row:
            continue

        text = text_scores.get(block_id, 0)
        graph = graph_scores.get(block_id, 0)
        recency = _recency_score(row["updated_at"])
        importance = _get_importance(conn, block_id)

        final = (WEIGHT_TEXT * text +
                 WEIGHT_GRAPH * graph +
                 WEIGHT_RECENCY * recency +
                 WEIGHT_IMPORTANCE * importance)

        scored.append((block_id, final))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


def _budget_pack(conn: sqlite3.Connection, scored_blocks: list[tuple[str, float]],
                 token_budget: int, focus_block_ids: list[str],
                 exclude_block_ids: list[str]) -> list[dict]:
    """Stage 4: Pack blocks into the context within the token budget."""
    result = []
    tokens_used = 0

    # Filter out excluded blocks
    exclude_set = set(exclude_block_ids)
    scored_blocks = [(bid, s) for bid, s in scored_blocks if bid not in exclude_set]

    # Ensure focus blocks are included at the top
    focus_set = set(focus_block_ids)
    focus_entries = [(bid, s) for bid, s in scored_blocks if bid in focus_set]
    non_focus = [(bid, s) for bid, s in scored_blocks if bid not in focus_set]
    ordered = focus_entries + non_focus

    for rank, (block_id, score) in enumerate(ordered):
        if tokens_used >= token_budget:
            break

        row = conn.execute(
            "SELECT id, title, content, block_type, created_at, updated_at FROM blocks WHERE id = ?",
            (block_id,)
        ).fetchone()
        if not row:
            continue

        block = dict(row)
        content = block["content"] or ""
        content_tokens = estimate_tokens(content)
        remaining = token_budget - tokens_used

        # Decide zoom level
        if rank < FULL_CONTENT_TOP_N or content_tokens <= remaining:
            zoom = "full"
            used_content = content
        else:
            # Try paragraph summary
            para = _get_summary(conn, block_id, "paragraph")
            if para and estimate_tokens(para) <= remaining:
                zoom = "paragraph"
                used_content = para
            else:
                # Try oneliner
                oneliner = _get_summary(conn, block_id, "oneliner")
                if oneliner and estimate_tokens(oneliner) <= remaining:
                    zoom = "oneliner"
                    used_content = oneliner
                else:
                    # Truncate content to fit
                    zoom = "truncated"
                    words = content.split()
                    max_words = int(remaining / TOKENS_PER_WORD)
                    used_content = " ".join(words[:max_words]) + "..." if max_words > 0 else ""

        used_tokens = estimate_tokens(used_content)
        if used_tokens == 0 and not block["title"]:
            continue

        # Add title overhead
        title_tokens = estimate_tokens(block["title"] or "")
        total_tokens = used_tokens + title_tokens + 5  # 5 for formatting overhead

        result.append({
            "block_id": block_id,
            "title": block["title"],
            "content": used_content,
            "block_type": block["block_type"],
            "zoom_level": zoom,
            "relevance_score": round(score, 4),
            "token_estimate": total_tokens,
        })

        tokens_used += total_tokens

    return result


def assemble_context(conn: sqlite3.Connection, task: str, *,
                     token_budget: int = 8000,
                     focus_block_ids: list[str] | None = None,
                     exclude_block_ids: list[str] | None = None,
                     max_depth: int = 3) -> dict:
    """
    Compile a relevant context package for a given task.

    Returns a dict with:
        - task: the original task string
        - blocks: list of context blocks with content and scores
        - total_tokens: estimated total tokens used
        - token_budget: the budget that was provided
        - stats: compilation statistics
    """
    focus = focus_block_ids or []
    exclude = exclude_block_ids or []

    # Stage 1: Seed selection
    text_scores = _seed_selection(conn, task)

    # Stage 2: Graph expansion
    graph_scores = _graph_expansion(conn, text_scores, max_depth=max_depth)

    # Stage 3: Score and rank
    scored = _compute_final_scores(conn, text_scores, graph_scores)

    # Stage 4: Budget packing
    blocks = _budget_pack(conn, scored, token_budget, focus, exclude)

    total_tokens = sum(b["token_estimate"] for b in blocks)

    return {
        "task": task,
        "blocks": blocks,
        "total_tokens": total_tokens,
        "token_budget": token_budget,
        "stats": {
            "seeds_found": len(text_scores),
            "candidates_expanded": len(graph_scores),
            "blocks_included": len(blocks),
        },
    }
