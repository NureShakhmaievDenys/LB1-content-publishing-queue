"""SQLite connection, schema initialization, and parameterized repository queries."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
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
_PATCH_ASSIGNMENTS = {
    "title": "title = ?",
    "draft": "draft = ?",
    "priority": "priority = ?",
    "editor_id": "editor_id = ?",
}


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Return a connection with foreign-key checks enabled."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def write_transaction(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Open an explicit BEGIN IMMEDIATE transaction before any read or write."""
    connection = sqlite3.connect(db_path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.execute("COMMIT")
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


def initialize_database(db_path: str | Path) -> None:
    """Create tables and seed the fixed editor directory without resetting data."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = connect(path)
    try:
        connection.executescript(SCHEMA)
        with connection:
            connection.executemany(
                "INSERT OR IGNORE INTO editors (id, name) VALUES (?, ?)",
                DEFAULT_EDITORS,
            )
    finally:
        connection.close()


def fetch_all_editors(db_path: str | Path) -> list[dict[str, Any]]:
    """Return the fixed editor directory ordered by ascending id."""
    connection = connect(db_path)
    try:
        rows = connection.execute(
            "SELECT id, name FROM editors ORDER BY id ASC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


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
    """Insert a new article in a single BEGIN IMMEDIATE transaction."""
    with write_transaction(db_path) as connection:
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
    return dict(row)


def fetch_all_articles(db_path: str | Path) -> list[dict[str, Any]]:
    """Return all articles ordered by ascending id."""
    connection = connect(db_path)
    try:
        rows = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles ORDER BY id ASC"
        ).fetchall()
        return [dict(row) for row in rows]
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
        return dict(row) if row is not None else None
    finally:
        connection.close()


def update_article_fields(
    db_path: str | Path,
    article_id: int,
    updates: Mapping[str, str | int | None],
) -> tuple[str, dict[str, Any] | None]:
    """M2 controlled mutation: non-atomic PATCH commits fields before editor check."""
    non_editor_updates = {
        key: value for key, value in updates.items() if key != "editor_id"
    }
    with write_transaction(db_path) as connection:
        row = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            return ("not_found", None)
        if row["status"] == "PUBLISHED":
            return ("published", None)
        if non_editor_updates and not all(
            row[key] == value for key, value in non_editor_updates.items()
        ):
            assignments = ", ".join(
                _PATCH_ASSIGNMENTS[key] for key in non_editor_updates
            )
            connection.execute(
                f"UPDATE articles SET {assignments} WHERE id = ?",
                [*non_editor_updates.values(), article_id],
            )

    with write_transaction(db_path) as connection:
        row = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            return ("not_found", None)
        if "editor_id" in updates:
            editor_id = updates["editor_id"]
            if editor_id is not None:
                editor = connection.execute(
                    "SELECT id FROM editors WHERE id = ?",
                    (editor_id,),
                ).fetchone()
                if editor is None:
                    return ("invalid_editor", None)
            if row["editor_id"] != editor_id:
                connection.execute(
                    "UPDATE articles SET editor_id = ? WHERE id = ?",
                    (editor_id, article_id),
                )
        updated = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
    if updated is None:
        raise RuntimeError("Failed to read updated article")
    return ("ok", dict(updated))


def update_article_status(
    db_path: str | Path,
    article_id: int,
    new_status: str,
    allowed_transitions: Mapping[str, frozenset[str]],
) -> tuple[str, dict[str, Any] | str | None]:
    """Atomically read current status, check transition, and update in one transaction."""
    with write_transaction(db_path) as connection:
        row = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            return ("not_found", None)
        current_status = row["status"]
        if new_status == current_status:
            return ("ok", dict(row))
        if new_status not in allowed_transitions[current_status]:
            return ("forbidden_transition", current_status)
        connection.execute(
            "UPDATE articles SET status = ? WHERE id = ? AND status = ?",
            (new_status, article_id, current_status),
        )
        updated = connection.execute(
            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
    if updated is None:
        raise RuntimeError("Failed to read article after status change")
    return ("ok", dict(updated))


def insert_comment(
    db_path: str | Path,
    article_id: int,
    author_id: int,
    text: str,
    created_at: str,
) -> dict[str, Any] | None:
    """Verify article existence and insert a comment in one BEGIN IMMEDIATE transaction."""
    with write_transaction(db_path) as connection:
        exists = connection.execute(
            "SELECT 1 FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if exists is None:
            return None
        cursor = connection.execute(
            """
            INSERT INTO comments (article_id, author_id, text, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (article_id, author_id, text, created_at),
        )
        return {
            "id": cursor.lastrowid,
            "article_id": article_id,
            "author_id": author_id,
            "text": text,
            "created_at": created_at,
        }


def fetch_comments_by_article_id(
    db_path: str | Path, article_id: int
) -> list[dict[str, Any]] | None:
    """Return comments for an article ordered by id, or None if article is missing."""
    connection = connect(db_path)
    try:
        exists = connection.execute(
            "SELECT 1 FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if exists is None:
            return None
        rows = connection.execute(
            """
            SELECT id, article_id, author_id, text, created_at
            FROM comments
            WHERE article_id = ?
            ORDER BY id ASC
            """,
            (article_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()
