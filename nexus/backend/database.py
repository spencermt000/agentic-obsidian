import sqlite3
import os
import sqlite_vec
import apsw
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "nexus.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_vec_connection():
    """Get an apsw connection with sqlite-vec loaded. Used for vector operations only."""
    conn = apsw.Connection(DB_PATH)
    conn.enable_load_extension(True)
    conn.load_extension(sqlite_vec.loadable_path())
    return conn


@contextmanager
def get_vec_db():
    """Context manager for vector-enabled database operations via apsw."""
    conn = get_vec_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL DEFAULT '',
                parent_id TEXT REFERENCES folders(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS blocks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL DEFAULT '',
                block_type TEXT DEFAULT 'note',
                folder_id TEXT REFERENCES folders(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                archived INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS edges (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL REFERENCES blocks(id) ON DELETE CASCADE,
                target_id TEXT NOT NULL REFERENCES blocks(id) ON DELETE CASCADE,
                edge_type TEXT DEFAULT 'link',
                created_at TEXT NOT NULL,
                UNIQUE(source_id, target_id, edge_type)
            );

            CREATE TABLE IF NOT EXISTS metadata (
                id TEXT PRIMARY KEY,
                block_id TEXT NOT NULL REFERENCES blocks(id) ON DELETE CASCADE,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(block_id, key)
            );

            CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id);
            CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id);
            CREATE INDEX IF NOT EXISTS idx_metadata_block ON metadata(block_id);
            CREATE INDEX IF NOT EXISTS idx_metadata_key ON metadata(key);
            CREATE INDEX IF NOT EXISTS idx_blocks_type ON blocks(block_type);
            CREATE INDEX IF NOT EXISTS idx_blocks_updated ON blocks(updated_at);
            CREATE INDEX IF NOT EXISTS idx_blocks_folder ON blocks(folder_id);
            CREATE INDEX IF NOT EXISTS idx_folders_parent ON folders(parent_id);
        """)

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                actor TEXT NOT NULL DEFAULT 'user',
                payload TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_events_entity ON events(entity_type, entity_id);
            CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
            CREATE INDEX IF NOT EXISTS idx_events_actor ON events(actor);
            CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at);

            CREATE TABLE IF NOT EXISTS proposals (
                id TEXT PRIMARY KEY,
                proposal_type TEXT NOT NULL,
                target_block_id TEXT REFERENCES blocks(id) ON DELETE CASCADE,
                actor TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                payload TEXT NOT NULL DEFAULT '{}',
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                resolved_by TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_proposals_status ON proposals(status);
            CREATE INDEX IF NOT EXISTS idx_proposals_target ON proposals(target_block_id);
            CREATE INDEX IF NOT EXISTS idx_proposals_actor ON proposals(actor);
        """)

        # Migrations: add columns to metadata if missing
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(metadata)").fetchall()}
        if "actor" not in cols:
            conn.execute("ALTER TABLE metadata ADD COLUMN actor TEXT NOT NULL DEFAULT 'user'")
        if "updated_at" not in cols:
            conn.execute("ALTER TABLE metadata ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")

        # FTS5 virtual table — can't use IF NOT EXISTS, so check manually
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='blocks_fts'"
        ).fetchone()
        if not row:
            conn.executescript("""
                CREATE VIRTUAL TABLE blocks_fts USING fts5(
                    title,
                    content,
                    content='blocks',
                    content_rowid='rowid'
                );

                CREATE TRIGGER blocks_ai AFTER INSERT ON blocks BEGIN
                    INSERT INTO blocks_fts(rowid, title, content)
                    VALUES (new.rowid, new.title, new.content);
                END;

                CREATE TRIGGER blocks_ad AFTER DELETE ON blocks BEGIN
                    INSERT INTO blocks_fts(blocks_fts, rowid, title, content)
                    VALUES('delete', old.rowid, old.title, old.content);
                END;

                CREATE TRIGGER blocks_au AFTER UPDATE ON blocks BEGIN
                    INSERT INTO blocks_fts(blocks_fts, rowid, title, content)
                    VALUES('delete', old.rowid, old.title, old.content);
                    INSERT INTO blocks_fts(rowid, title, content)
                    VALUES (new.rowid, new.title, new.content);
                END;
            """)

    # Vector embeddings table (sqlite-vec) via apsw
    with get_vec_db() as vconn:
        vec_exists = vconn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='block_embeddings'"
        ).fetchone()
        if not vec_exists:
            vconn.execute("""
                CREATE VIRTUAL TABLE block_embeddings USING vec0(
                    block_id TEXT PRIMARY KEY,
                    embedding float[384]
                )
            """)
