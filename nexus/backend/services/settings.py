"""Settings persistence — stores LLM provider config in SQLite."""

import json
import sqlite3
from ..database import get_db


def _ensure_table(conn: sqlite3.Connection):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)


def get_setting(key: str, default=None):
    """Get a setting value."""
    with get_db() as conn:
        _ensure_table(conn)
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row:
            try:
                return json.loads(row["value"])
            except (json.JSONDecodeError, TypeError):
                return row["value"]
        return default


def set_setting(key: str, value):
    """Set a setting value."""
    with get_db() as conn:
        _ensure_table(conn)
        json_val = json.dumps(value)
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = ?",
            (key, json_val, json_val)
        )


def get_all_settings() -> dict:
    """Get all settings as a dict."""
    with get_db() as conn:
        _ensure_table(conn)
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        result = {}
        for r in rows:
            try:
                result[r["key"]] = json.loads(r["value"])
            except (json.JSONDecodeError, TypeError):
                result[r["key"]] = r["value"]
        return result


def get_llm_config() -> dict:
    """Get the current LLM configuration."""
    return {
        "provider": get_setting("llm.provider", "ollama"),
        "model": get_setting("llm.model", ""),
        "api_key": get_setting("llm.api_key", ""),
        "ollama_base_url": get_setting("llm.ollama_base_url", "http://localhost:11434"),
    }


def set_llm_config(provider: str = None, model: str = None,
                    api_key: str = None, ollama_base_url: str = None):
    """Update LLM configuration."""
    if provider is not None:
        set_setting("llm.provider", provider)
    if model is not None:
        set_setting("llm.model", model)
    if api_key is not None:
        set_setting("llm.api_key", api_key)
    if ollama_base_url is not None:
        set_setting("llm.ollama_base_url", ollama_base_url)
