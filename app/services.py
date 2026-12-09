"""Business operations for articles and comments."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database import connect, fetch_article_by_id, insert_article
from app.schemas import (
    ArticleCreate,
    ArticlePatch,
    ArticleResponse,
    SchemaValidationError,
    StatusChange,
)

ALLOWED_STATUS_TRANSITIONS = {"DRAFT": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}), "IN_REVIEW": frozenset({"IN_REVIEW", "PUBLISHED"}), "PUBLISHED": frozenset({"PUBLISHED"})}
_COLUMNS = "id, title, draft, status, priority, editor_id, created_at"
_ASSIGNMENTS = {"title": "title = ?", "draft": "draft = ?", "priority": "priority = ?", "editor_id": "editor_id = ?"}


class ArticleNotFoundError(LookupError):
    def __init__(self, article_id: int) -> None:
        self.article_id = article_id

    def to_detail(self) -> dict[str, str | int]:
        return {"resource": "article", "id": self.article_id}


class ArticleConflictError(ValueError):
    def __init__(self, field: str, reason: str) -> None:
        self.field, self.reason = field, reason

    def to_detail(self) -> dict[str, str]:
        return {"field": self.field, "reason": self.reason}


def _article(row: sqlite3.Row) -> ArticleResponse:
    return ArticleResponse(**dict(row))


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def create_article(db_path: str | Path, payload: ArticleCreate) -> ArticleResponse:
    return ArticleResponse(**insert_article(db_path, title=payload.title, draft=payload.draft, status="DRAFT", priority=payload.priority, editor_id=payload.editor_id, created_at=_timestamp()))


def list_articles(db_path: str | Path, status: str | None = None, priority: str | None = None) -> list[ArticleResponse]:
    clauses, values = [], []
    if status is not None:
        clauses.append("status = ?")
        values.append(status)
    if priority is not None:
        clauses.append("priority = ?")
        values.append(priority)
    query = f"SELECT {_COLUMNS} FROM articles" + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY id"
    with connect(db_path) as connection:
        return [_article(row) for row in connection.execute(query, values).fetchall()]


def get_article(db_path: str | Path, article_id: int) -> ArticleResponse:
    row = fetch_article_by_id(db_path, article_id)
    if row is None:
        raise ArticleNotFoundError(article_id)
    return ArticleResponse(**row)


def patch_article(db_path: str | Path, article_id: int, patch: ArticlePatch) -> ArticleResponse:
    with connect(db_path) as connection:
        row = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)
        if row["status"] == "PUBLISHED":
            raise ArticleConflictError("status", "published article cannot be edited")
        if "editor_id" in patch.updates and patch.updates["editor_id"] is not None and connection.execute("SELECT id FROM editors WHERE id = ?", (patch.updates["editor_id"],)).fetchone() is None:
            raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")
        if all(row[k] == v for k, v in patch.updates.items()):
            return _article(row)
        connection.execute(f"UPDATE articles SET {', '.join(_ASSIGNMENTS[k] for k in patch.updates)} WHERE id = ?", [*patch.updates.values(), article_id])
        updated = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
    assert updated is not None
    return _article(updated)


def change_article_status(db_path: str | Path, article_id: int, change: StatusChange) -> ArticleResponse:
    with connect(db_path) as connection:
        row = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)
        if change.status == row["status"]:
            return _article(row)
        if change.status not in ALLOWED_STATUS_TRANSITIONS[row["status"]]:
            raise ArticleConflictError("status", f"transition from {row['status']} to {change.status} is not allowed")
        connection.execute("UPDATE articles SET status = ? WHERE id = ? AND status = ?", (change.status, article_id, row["status"]))
        updated = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
    assert updated is not None
    return _article(updated)


def create_comment(db_path: str | Path, article_id: int, author_id: int, text: str) -> dict[str, Any]:
    with connect(db_path) as connection:
        if connection.execute("SELECT 1 FROM articles WHERE id = ?", (article_id,)).fetchone() is None:
            raise ArticleNotFoundError(article_id)
        created_at = _timestamp()
        cursor = connection.execute("INSERT INTO comments (article_id, author_id, text, created_at) VALUES (?, ?, ?, ?)", (article_id, author_id, text, created_at))
        return {"id": cursor.lastrowid, "article_id": article_id, "author_id": author_id, "text": text, "created_at": created_at}


def list_comments(db_path: str | Path, article_id: int) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        if connection.execute("SELECT 1 FROM articles WHERE id = ?", (article_id,)).fetchone() is None:
            raise ArticleNotFoundError(article_id)
        return [dict(row) for row in connection.execute("SELECT id, article_id, author_id, text, created_at FROM comments WHERE article_id = ? ORDER BY id", (article_id,)).fetchall()]


def matches_priority(article: Mapping[str, Any], value: str | None) -> bool:
    return value is None or article["priority"] == value
