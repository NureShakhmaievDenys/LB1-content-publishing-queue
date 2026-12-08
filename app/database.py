"""SQLite connection and idempotent schema initialization."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS editors (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    draft TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'IN_REVIEW', 'PUBLISHED')),
    priority TEXT NOT NULL CHECK (priority IN ('low', 'normal', 'high')),
    editor_id INTEGER REFERENCES editors(id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL REFERENCES articles(id),
    author_id INTEGER NOT NULL REFERENCES editors(id),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

DEFAULT_EDITORS = ((1, "Editor A"), (2, "Editor B"))


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Return a connection with foreign-key checks enabled."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(db_path: str | Path) -> None:
    """Create tables and seed the fixed editor directory without resetting data."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        connection.executescript(SCHEMA)
        connection.executemany(
            "INSERT OR IGNORE INTO editors (id, name) VALUES (?, ?)",
            DEFAULT_EDITORS,
        )

