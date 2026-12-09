"""Business operations for article creation and updates."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.database import (
    connect,
    fetch_all_articles,
    fetch_article_by_id,
    insert_article,
)
from app.schemas import (
    ArticleCreate,
    ArticlePatch,
    ArticleResponse,
    SchemaValidationError,
    StatusChange,
)

ALLOWED_STATUS_TRANSITIONS = {
    "DRAFT": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}),
    "IN_REVIEW": frozenset({"IN_REVIEW", "PUBLISHED"}),
    "PUBLISHED": frozenset({"PUBLISHED"}),
}
_COLUMNS = "id, title, draft, status, priority, editor_id, created_at"
_ASSIGNMENTS = {
    "title": "title = ?",
    "draft": "draft = ?",
    "priority": "priority = ?",
    "editor_id": "editor_id = ?",
}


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


def _to_article(row: sqlite3.Row) -> ArticleResponse:
    return ArticleResponse(**dict(row))


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def create_article(db_path: str | Path, payload: ArticleCreate) -> ArticleResponse:
    record = insert_article(
        db_path,
        title=payload.title,
        draft=payload.draft,
        status="DRAFT",
        priority=payload.priority,
        editor_id=payload.editor_id,
        created_at=_utc_now_iso(),
    )
    return ArticleResponse(**record)


def list_articles(db_path: str | Path) -> list[ArticleResponse]:
    return [ArticleResponse(**record) for record in fetch_all_articles(db_path)]


def get_article(db_path: str | Path, article_id: int) -> ArticleResponse:
    record = fetch_article_by_id(db_path, article_id)
    if record is None:
        raise ArticleNotFoundError(article_id)
    return ArticleResponse(**record)


def patch_article(db_path: str | Path, article_id: int, patch: ArticlePatch) -> ArticleResponse:
    with connect(db_path) as connection:
        row = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)
        if row["status"] == "PUBLISHED":
            raise ArticleConflictError("status", "published article cannot be edited")
        if "editor_id" in patch.updates and patch.updates["editor_id"] is not None:
            editor = connection.execute("SELECT id FROM editors WHERE id = ?", (patch.updates["editor_id"],)).fetchone()
            if editor is None:
                raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")
        if all(row[field] == value for field, value in patch.updates.items()):
            return _to_article(row)
        assignments = [_ASSIGNMENTS[field] for field in patch.updates]
        values = [*patch.updates.values(), article_id]
        connection.execute(f"UPDATE articles SET {', '.join(assignments)} WHERE id = ?", values)
        updated = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
    assert updated is not None
    return _to_article(updated)


def change_article_status(db_path: str | Path, article_id: int, change: StatusChange) -> ArticleResponse:
    with connect(db_path) as connection:
        row = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)
        if change.status == row["status"]:
            return _to_article(row)
        if change.status not in ALLOWED_STATUS_TRANSITIONS[row["status"]]:
            raise ArticleConflictError("status", f"transition from {row['status']} to {change.status} is not allowed")
        connection.execute(
            "UPDATE articles SET status = ? WHERE id = ? AND status = ?",
            (change.status, article_id, row["status"]),
        )
        updated = connection.execute(f"SELECT {_COLUMNS} FROM articles WHERE id = ?", (article_id,)).fetchone()
    assert updated is not None
    return _to_article(updated)
