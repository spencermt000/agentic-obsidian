"""Graph traversal service layer."""

import sqlite3


def get_full_graph(conn: sqlite3.Connection) -> dict:
    """Get the full graph of all non-archived blocks and their edges."""
    blocks = conn.execute(
        "SELECT id, title, block_type FROM blocks WHERE archived = 0"
    ).fetchall()

    nodes = []
    for b in blocks:
        count = conn.execute(
            "SELECT COUNT(*) FROM edges WHERE source_id = ? OR target_id = ?",
            (b["id"], b["id"])
        ).fetchone()[0]
        nodes.append({
            "id": b["id"],
            "title": b["title"],
            "type": b["block_type"],
            "connections": count,
        })

    edges = conn.execute("SELECT source_id, target_id, edge_type FROM edges").fetchall()
    return {
        "nodes": nodes,
        "edges": [{"source": e["source_id"], "target": e["target_id"], "type": e["edge_type"]} for e in edges],
    }


def get_local_graph(conn: sqlite3.Connection, block_id: str, depth: int = 2) -> dict:
    """Get the local graph around a block up to N hops."""
    visited = set()
    nodes = []
    edges = []
    queue = [(block_id, 0)]

    while queue:
        current_id, current_depth = queue.pop(0)
        if current_id in visited or current_depth > depth:
            continue
        visited.add(current_id)

        block = conn.execute(
            "SELECT id, title, block_type FROM blocks WHERE id = ? AND archived = 0",
            (current_id,)
        ).fetchone()
        if not block:
            continue

        conn_count = conn.execute(
            "SELECT COUNT(*) FROM edges WHERE source_id = ? OR target_id = ?",
            (current_id, current_id)
        ).fetchone()[0]

        nodes.append({
            "id": block["id"],
            "title": block["title"],
            "type": block["block_type"],
            "connections": conn_count,
        })

        related_edges = conn.execute(
            "SELECT id, source_id, target_id, edge_type FROM edges WHERE source_id = ? OR target_id = ?",
            (current_id, current_id)
        ).fetchall()

        for edge in related_edges:
            edge_dict = {
                "source": edge["source_id"],
                "target": edge["target_id"],
                "type": edge["edge_type"],
            }
            if edge_dict not in edges:
                edges.append(edge_dict)

            neighbor = edge["target_id"] if edge["source_id"] == current_id else edge["source_id"]
            if neighbor not in visited:
                queue.append((neighbor, current_depth + 1))

    return {"nodes": nodes, "edges": edges}


def find_path(conn: sqlite3.Connection, from_id: str, to_id: str, max_depth: int = 6) -> list[dict] | None:
    """Find the shortest path between two blocks via BFS. Returns list of {id, title} or None."""
    if from_id == to_id:
        row = conn.execute("SELECT id, title FROM blocks WHERE id = ?", (from_id,)).fetchone()
        return [dict(row)] if row else None

    visited = {from_id}
    # Each queue entry: (current_id, path_so_far)
    queue = [(from_id, [from_id])]

    while queue:
        current_id, path = queue.pop(0)
        if len(path) > max_depth:
            continue

        edges = conn.execute(
            "SELECT source_id, target_id FROM edges WHERE source_id = ? OR target_id = ?",
            (current_id, current_id)
        ).fetchall()

        for edge in edges:
            neighbor = edge["target_id"] if edge["source_id"] == current_id else edge["source_id"]
            if neighbor in visited:
                continue
            visited.add(neighbor)

            new_path = path + [neighbor]
            if neighbor == to_id:
                # Resolve IDs to titles
                result = []
                for bid in new_path:
                    row = conn.execute("SELECT id, title FROM blocks WHERE id = ?", (bid,)).fetchone()
                    if row:
                        result.append(dict(row))
                return result

            queue.append((neighbor, new_path))

    return None
