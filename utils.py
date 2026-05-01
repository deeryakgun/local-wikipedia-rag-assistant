"""
Shared helper utilities used across the project.
"""

import os
import sqlite3
from config import SQLITE_DB, DATA_DIR


def ensure_data_dir():
    """Create the data directory if it doesn't exist."""
    os.makedirs(DATA_DIR, exist_ok=True)


def get_db_connection():
    """Return a SQLite connection, creating the database and tables if needed."""
    ensure_data_dir()
    conn = sqlite3.connect(SQLITE_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT    NOT NULL UNIQUE,
            type        TEXT    NOT NULL CHECK(type IN ('person', 'place')),
            content     TEXT    NOT NULL,
            ingested_at TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id    INTEGER NOT NULL,
            chunk_index   INTEGER NOT NULL,
            content       TEXT    NOT NULL,
            FOREIGN KEY (article_id) REFERENCES articles(id),
            UNIQUE(article_id, chunk_index)
        )
    """)
    conn.commit()
    return conn


def print_progress(current, total, label=""):
    """Simple progress indicator for terminal output."""
    pct = int(current / total * 100) if total else 0
    bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
    print(f"\r  [{bar}] {pct:3d}% ({current}/{total}) {label}", end="", flush=True)
    if current == total:
        print()
