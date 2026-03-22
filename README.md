# Nexus

A local-first, agent-native knowledge base. Think Obsidian meets AI — your notes form a graph, and LLM agents can search, reason over, and collaborate on them.

Built with Python/FastAPI, React/TipTap, SQLite, and D3.js.

## What makes it different

- **Local-first**: Everything runs on your machine. SQLite database, local embeddings (sentence-transformers), optional local LLMs via Ollama. No data leaves your laptop unless you choose a cloud LLM.
- **Agent-native**: Not AI bolted onto a note app. The architecture was designed from day one for agents — block-level UUIDs, typed edges, a metadata layer for agent annotations, an MCP server, and a context compiler that assembles relevant knowledge for any task.
- **Multi-agent roundtable**: Multiple LLM agents (even different providers — Claude + GPT + Gemini) can independently analyze a note, debate each other, and converge on recommendations.
- **Hybrid retrieval**: FTS5 keyword search + semantic embeddings + graph traversal. The context compiler scores and ranks blocks by text relevance, graph proximity, recency, and importance.

## Quick start

```bash
# Clone
git clone https://github.com/your-username/nexus.git
cd nexus

# Backend
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows
pip install -r requirements.txt
cd nexus
python -m uvicorn backend.main:app --reload --port 8000

# Frontend (new terminal)
cd nexus/frontend
npm install
npm run dev
```

Open **http://localhost:5173** — the frontend proxies API calls to the backend.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  Frontend (React + Vite)                                      │
│  TipTap Editor │ D3 Graph │ Chat Panel │ Proposal Queue       │
├──────────────────────────────────────────────────────────────┤
│  REST API (FastAPI)                                           │
│  /blocks /edges /search /graph /context /agent /sessions ...  │
├──────────────────────────────────────────────────────────────┤
│  Service Layer                                                │
│  blocks │ search │ graph │ context │ agent │ embeddings │ llm │
├──────────────────────────────────────────────────────────────┤
│  SQLite                                                       │
│  blocks │ edges │ metadata │ events │ proposals │ embeddings  │
├──────────────────────────────────────────────────────────────┤
│  MCP Server (stdio)                                           │
│  14 tools for external agents (Claude Code, Cursor, etc.)     │
└──────────────────────────────────────────────────────────────┘
```

### Stack

| Layer | Tech |
|-------|------|
| Editor | TipTap (ProseMirror) with markdown, wikilink autocomplete |
| Frontend | React 18, Zustand, Tailwind CSS, D3.js |
| Backend | Python 3.11+, FastAPI, Pydantic |
| Database | SQLite (WAL mode) + FTS5 + sqlite-vec |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2, 384-dim, runs locally) |
| LLM Providers | Anthropic, OpenAI, Google Gemini, Ollama |
| Agent Protocol | MCP (Model Context Protocol) via stdio |

## Features

### Knowledge base
- **Markdown editor** with live preview (TipTap)
- **Wikilinks** (`[[Note Title]]`) with autocomplete — auto-creates edges in the graph
- **Backlinks panel** showing what links to the current note
- **Graph visualization** — D3 force-directed graph, click nodes to navigate
- **Full-text search** powered by SQLite FTS5
- **Folders** with drag-and-drop organization
- **Command palette** (Cmd+K) for quick actions

### Agent layer
- **Chat with your KB** — ask questions, the agent searches and reads your notes to answer (RAG)
- **Multi-provider LLM support** — Anthropic (Claude), OpenAI (GPT), Google (Gemini), Ollama (local)
- **Tool-calling agent loop** — the agent has 9 tools to search, read, annotate, and traverse your knowledge graph
- **Multi-hop retrieval** — the agent searches iteratively, follows graph edges, and chases references instead of returning the first hit
- **Auto-summarize** — generate multi-zoom summaries (one-liner, paragraph, full) stored as metadata
- **Auto-tag** — generate tags and importance scores
- **Topic index** — agent scans all notes and generates a map of themes/clusters

### Context compiler
The `assemble_context(task, token_budget)` function is the core retrieval engine:

1. **Seed selection** — hybrid search (FTS5 keywords + semantic embeddings) finds starting points
2. **Graph expansion** — weighted BFS from seeds with per-edge-type decay (parent edges are more relevant than "related" edges)
3. **Scoring** — blends text relevance (50%), graph proximity (30%), recency (10%), and importance (10%)
4. **Token budgeting** — greedy packing with multi-zoom summary fallback (uses paragraph/oneliner summaries when full content won't fit)

### Multi-agent roundtable
Multiple agents discuss a note or topic in three phases:

1. **Diverge** — each agent independently analyzes (with full KB tool access)
2. **Discuss** — agents read each other's analyses and respond with agreements, disagreements, new insights
3. **Converge** — a synthesizer produces consensus, key insights, recommended actions, and open questions

Each agent can use a different provider/model and have a custom persona.

### MCP server
Nexus exposes 14 tools via the Model Context Protocol, so external agents (Claude Code, Cursor, etc.) can interact with your knowledge base:

```json
{
  "mcpServers": {
    "nexus": {
      "command": "python",
      "args": ["-m", "nexus.backend.mcp_server"],
      "cwd": "/path/to/nexus"
    }
  }
}
```

**Tools:**
| Tool | Description |
|------|-------------|
| `nexus_search` | Full-text keyword search |
| `nexus_read_block` | Read a note by ID |
| `nexus_read_block_by_title` | Read a note by title |
| `nexus_list_blocks` | List notes with filters |
| `nexus_assemble_context` | Smart context assembly for a task |
| `nexus_local_graph` | Get graph neighborhood |
| `nexus_find_path` | Shortest path between notes |
| `nexus_annotate` | Write metadata on a note |
| `nexus_summarize_block` | Write multi-zoom summaries |
| `nexus_create_block` | Propose a new note (approval queue) |
| `nexus_update_block` | Propose an edit (approval queue) |
| `nexus_create_edge` | Create a relationship |
| `nexus_list_proposals` | View pending proposals |
| `nexus_recent_changes` | Event log / changelog |

### Proposal system (human-in-the-loop)
Agent writes are two-tiered:
- **Direct**: annotations, summaries, tags, `reference`/`related` edges (low stakes)
- **Approval required**: content edits, new blocks, `link`/`parent` edges (affects what you see)

Proposals show up in the Agent Queue with approve/reject/bulk actions.

### Event log
Every mutation is logged with actor (`user` or `agent:<name>`), entity, and payload. Supports temporal queries like "what changed since yesterday."

## Project structure

```
nexus/
├── backend/
│   ├── main.py                # FastAPI app + router registration
│   ├── database.py            # SQLite connection, migrations, schema
│   ├── models.py              # Pydantic models
│   ├── mcp_server.py          # MCP server (14 tools, stdio transport)
│   ├── routers/               # HTTP endpoints (thin wrappers)
│   │   ├── blocks.py          # CRUD + metadata sub-routes
│   │   ├── edges.py           # Edge CRUD
│   │   ├── search.py          # FTS5 search
│   │   ├── graph.py           # Full + local graph
│   │   ├── context.py         # Context compiler endpoint
│   │   ├── agent.py           # Chat, actions, settings
│   │   ├── sessions.py        # Multi-agent roundtable
│   │   ├── embeddings.py      # Embed + semantic search
│   │   ├── proposals.py       # Approval queue
│   │   ├── events.py          # Event log
│   │   ├── metadata.py        # Metadata by key
│   │   └── folders.py         # Folder CRUD
│   └── services/              # Business logic (shared by REST + MCP)
│       ├── blocks.py          # Block CRUD + wikilink sync
│       ├── edges.py           # Edge CRUD
│       ├── search.py          # FTS5 queries
│       ├── graph.py           # BFS traversal, find_path
│       ├── context.py         # 4-stage context compiler
│       ├── agent.py           # Tool-calling agent loop + presets
│       ├── session.py         # Multi-agent orchestrator
│       ├── llm.py             # Multi-provider LLM client
│       ├── embeddings.py      # Local embeddings + hybrid search
│       ├── metadata.py        # Metadata CRUD with actor tracking
│       ├── proposals.py       # Proposal lifecycle
│       ├── events.py          # Event logging
│       ├── settings.py        # Persistent settings
│       ├── folders.py         # Folder CRUD
│       └── markdown.py        # Wikilink extraction
├── frontend/
│   └── src/
│       ├── App.jsx            # Layout + view switching
│       ├── components/
│       │   ├── Editor.jsx     # TipTap markdown editor
│       │   ├── Sidebar.jsx    # Nav, search, folders, quick actions
│       │   ├── GraphView.jsx  # D3 force graph
│       │   ├── BacklinksPanel.jsx  # Backlinks + annotations + chat tabs
│       │   ├── ChatPanel.jsx  # Agent chat with settings
│       │   ├── SessionView.jsx # Multi-agent roundtable UI
│       │   ├── ProposalQueue.jsx # Approval queue UI
│       │   └── CommandPalette.jsx # Cmd+K actions
│       ├── hooks/             # useBlocks, useSearch, useGraph
│       ├── stores/appStore.js # Zustand global state
│       └── lib/api.js         # Fetch wrapper for all endpoints
└── nexus.db                   # SQLite database (gitignored)
```

## Database schema

```sql
-- Notes
blocks (id, title, content, block_type, folder_id, created_at, updated_at, archived)

-- Typed relationships
edges (id, source_id, target_id, edge_type, created_at)

-- Agent annotations (key-value per block)
metadata (id, block_id, key, value, actor, created_at, updated_at)

-- Full-text search
blocks_fts USING fts5(title, content)

-- Semantic embeddings (384-dim, via sqlite-vec/apsw)
block_embeddings USING vec0(block_id TEXT PRIMARY KEY, embedding float[384])

-- Audit trail
events (id, event_type, entity_type, entity_id, actor, payload, created_at)

-- Agent approval queue
proposals (id, proposal_type, target_block_id, actor, status, payload, reason, ...)

-- LLM chat
conversations (id, title, created_at, updated_at)
chat_messages (id, conversation_id, role, content, tool_calls, created_at)

-- Multi-agent sessions
sessions (id, target_block_id, task, status, phase, agents, ...)
session_turns (id, session_id, agent_name, phase, content, tool_calls, created_at)

-- Config
settings (key, value)
folders (id, name, parent_id, created_at, updated_at)
```

## Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| Cmd+K | Command palette |
| Cmd+N | New note |
| Cmd+G | Toggle graph view |
| Cmd+[ | Toggle sidebar |
| Cmd+] | Toggle right panel |

## API endpoints

The backend exposes ~30 REST endpoints. Key ones:

| Method | Path | Description |
|--------|------|-------------|
| GET/POST | `/api/blocks` | List/create notes |
| GET/PUT/DELETE | `/api/blocks/:id` | Read/update/archive note |
| GET | `/api/search?q=` | Full-text search |
| GET | `/api/graph` | Full graph for visualization |
| POST | `/api/context/compile` | Context compiler |
| POST | `/api/agent/chat` | Chat with agent |
| POST | `/api/agent/action` | One-shot actions (summarize, tag, topic_index) |
| GET/PUT | `/api/agent/settings` | LLM provider config |
| POST | `/api/sessions` | Create multi-agent session |
| POST | `/api/sessions/:id/run` | Run roundtable |
| GET | `/api/embeddings/hybrid?q=` | Hybrid search |
| POST | `/api/embeddings/embed-all` | Batch embed all notes |
| GET/POST | `/api/proposals` | Approval queue |
| GET | `/api/events` | Event log |

## Configuration

### LLM provider setup

Configure via the Chat panel settings button, or directly:

```bash
# Set provider and API key
curl -X PUT http://localhost:8000/api/agent/settings \
  -H "Content-Type: application/json" \
  -d '{"provider": "anthropic", "api_key": "sk-ant-..."}'

# Or use Ollama (no API key needed)
curl -X PUT http://localhost:8000/api/agent/settings \
  -H "Content-Type: application/json" \
  -d '{"provider": "ollama", "model": "llama3.1"}'
```

### Building embeddings

Embeddings are auto-generated when notes are created/updated. To embed all existing notes:

```bash
curl -X POST http://localhost:8000/api/embeddings/embed-all
```

The first call downloads the model (~80MB). Subsequent calls are fast.

## Design decisions

- **SQLite over Postgres** — local-first, zero-config, single-file database. WAL mode for concurrent reads.
- **sqlite-vec via apsw** — macOS system Python doesn't support `enable_load_extension`, so vector operations use apsw (Another Python SQLite Wrapper) while everything else uses stdlib sqlite3.
- **sentence-transformers over API embeddings** — keeps it local-first. all-MiniLM-L6-v2 is small (80MB), fast, and good enough. No API calls, no data leaves your machine.
- **Hybrid search over pure vector** — keyword search catches exact matches that embeddings miss; embeddings catch semantic matches that keywords miss. Combined scoring gives the best of both.
- **Two-tier agent writes** — annotations are direct (the agent's scratchpad), content edits require approval (the human stays in control).
- **Service layer pattern** — business logic lives in `services/`, shared by REST routers and the MCP server. No duplication.
- **Multi-provider LLM** — unified interface across Anthropic/OpenAI/Gemini/Ollama with per-provider tool schema translation.

## Contributing

This is early-stage software. The architecture is solid but there's plenty of room for improvement:

- **Streaming responses** — the chat currently waits for the full response. SSE streaming would make it feel much snappier.
- **Better graph viz** — the D3 force graph works but could use clustering, filtering, and local graph mode in the UI.
- **Daily notes** — the backend has a daily notes router stub but it's not wired up in the frontend.
- **Embedding model config** — currently hardcoded to all-MiniLM-L6-v2. Could be configurable.
- **Tests** — there are none. The service layer is well-structured for testing.
- **Auth** — there is none. This is a single-user local app. If you want to deploy it, add auth.

## License

MIT
