"""
SQLite schema initialisation and helper functions for the clips table.
"""
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional

from config import DB_PATH


def get_connection() -> sqlite3.Connection:
    """Return a connection to the clips database (creates if missing)."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Create the clips table if it doesn't exist."""
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clips (
            clip_id TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            clip_path TEXT NOT NULL,
            game_title TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'ready',
            caption TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            scheduled_time TEXT,
            platform TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def insert_clip(
    clip_id: str,
    source_file: str,
    clip_path: str,
    game_title: str = "MLBB",
    status: str = "ready",
) -> None:
    """Insert a new clip row."""
    conn = get_connection()
    conn.execute(
        """
        INSERT OR IGNORE INTO clips
            (clip_id, source_file, clip_path, game_title, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (clip_id, source_file, clip_path, game_title, status,
         datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()