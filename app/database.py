"""SQLite connection, schema initialization, and parameterized queries."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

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

ARTICLE_COLUMNS = "id, title, draft, status, priority, editor_id, created_at"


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


def _row_to_article_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "draft": row["draft"],
        "status": row["status"],
        "priority": row["priority"],
        "editor_id": row["editor_id"],
        "created_at": row["created_at"],
    }


def insert_article(
    db_path: str | Path,
    *,
    title: str,
    draft: str,
    status: str,
    priority: str,
    editor_id: int | None,
    created_at: str,
) -> dict[str, Any]:
    """Insert a new article in a single SQLite transaction and return the stored row."""
    connection = connect(db_path)
    try:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO articles (title, draft, status, priority, editor_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (title, draft, status, priority, editor_id, created_at),
            )
            article_id = cursor.lastrowid
            row = connection.execute(
                f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
                (article_id,),
            ).fetchone()
        if row is None:
            raise RuntimeError("Failed to read inserted article")
        return _row_to_article_dict(row)
    finally:
        connection.close()


def fetch_all_articles(db_path: str | Path) -> list[dict[str, Any]]:
    """Return all articles ordered by ascending id."""
    connection = connect(db_path)
    try:
        rows = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles ORDER BY id ASC"
        ).fetchall()
        return [_row_to_article_dict(row) for row in rows]
    finally:
        connection.close()


def fetch_article_by_id(
    db_path: str | Path, article_id: int
) -> dict[str, Any] | None:
    """Return a single article by id, or None if it does not exist."""
    connection = connect(db_path)
    try:
        row = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        return _row_to_article_dict(row) if row is not None else None
    finally:
        connection.close()
