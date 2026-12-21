"""Business operations for editors, articles, and comments."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database import (
    fetch_all_articles,
    fetch_all_editors,
    fetch_article_by_id,
    fetch_comments_by_article_id,
    insert_article,
    insert_comment,
    update_article_fields,
    update_article_status,
)
from app.schemas import (
    ArticleCreate,
    ArticlePatch,
    ArticleResponse,
    EditorResponse,
    SchemaValidationError,
    StatusChange,
)

ALLOWED_STATUS_TRANSITIONS = {
    "DRAFT": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}),
    "IN_REVIEW": frozenset({"IN_REVIEW", "PUBLISHED"}),
    "PUBLISHED": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}),
}


class ArticleNotFoundError(LookupError):
    """Domain error raised when an article with the requested id does not exist."""

    def __init__(self, article_id: int) -> None:
        self.article_id = article_id

    def to_detail(self) -> dict[str, str | int]:
        return {"resource": "article", "id": self.article_id}


class ArticleConflictError(ValueError):
    """Domain error raised on disallowed status transition or editing PUBLISHED."""

    def __init__(self, field: str, reason: str) -> None:
        self.field, self.reason = field, reason

    def to_detail(self) -> dict[str, str]:
        return {"field": self.field, "reason": self.reason}


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def matches_status(article: Mapping[str, Any], value: str | None) -> bool:
    """Return True if value is None or strictly matches article['status']."""
    return value is None or article["status"] == value


def matches_priority(article: Mapping[str, Any], value: str | None) -> bool:
    """Return True if value is None or strictly matches article['priority']."""
    return value is None or article["priority"] == value


def list_editors(db_path: str | Path) -> list[EditorResponse]:
    """Return the fixed editor directory ordered by id."""
    return [EditorResponse(**row) for row in fetch_all_editors(db_path)]


def create_article(db_path: str | Path, payload: ArticleCreate) -> ArticleResponse:
    """Create a new article with default status DRAFT and server UTC timestamp."""
    record = insert_article(
        db_path,
        title=payload.title,
        draft=payload.draft,
        status="DRAFT",
        priority=payload.priority,
        editor_id=payload.editor_id,
        created_at=_timestamp(),
    )
    return ArticleResponse(**record)


def list_articles(
    db_path: str | Path,
    status: str | None = None,
    priority: str | None = None,
) -> list[ArticleResponse]:
    """Return articles ordered by ascending id filtered with logical AND."""
    rows = fetch_all_articles(db_path)
    filtered = [
        row
        for row in rows
        if matches_status(row, status) and matches_priority(row, priority)
    ]
    return [ArticleResponse(**row) for row in filtered]


def get_article(db_path: str | Path, article_id: int) -> ArticleResponse:
    """Return a single article by id or raise ArticleNotFoundError."""
    row = fetch_article_by_id(db_path, article_id)
    if row is None:
        raise ArticleNotFoundError(article_id)
    return ArticleResponse(**row)


def patch_article(
    db_path: str | Path, article_id: int, patch: ArticlePatch
) -> ArticleResponse:
    """Apply validated partial changes atomically inside one transaction."""
    outcome, data = update_article_fields(db_path, article_id, patch.updates)
    if outcome == "not_found":
        raise ArticleNotFoundError(article_id)
    if outcome == "published":
        raise ArticleConflictError("status", "published article cannot be edited")
    if outcome == "invalid_editor":
        raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")
    assert data is not None
    return ArticleResponse(**data)


def change_article_status(
    db_path: str | Path, article_id: int, change: StatusChange
) -> ArticleResponse:
    """Change article status inside one BEGIN IMMEDIATE transaction."""
    outcome, data = update_article_status(
        db_path, article_id, change.status, ALLOWED_STATUS_TRANSITIONS
    )
    if outcome == "not_found":
        raise ArticleNotFoundError(article_id)
    if outcome == "forbidden_transition":
        raise ArticleConflictError(
            "status",
            f"transition from {data} to {change.status} is not allowed",
        )
    assert isinstance(data, dict)
    return ArticleResponse(**data)


def create_comment(
    db_path: str | Path, article_id: int, author_id: int, text: str
) -> dict[str, Any]:
    """Create a comment for an existing article (including PUBLISHED)."""
    record = insert_comment(db_path, article_id, author_id, text, _timestamp())
    if record is None:
        raise ArticleNotFoundError(article_id)
    return record


def list_comments(db_path: str | Path, article_id: int) -> list[dict[str, Any]]:
    """List comments for an existing article ordered by ascending id."""
    rows = fetch_comments_by_article_id(db_path, article_id)
    if rows is None:
        raise ArticleNotFoundError(article_id)
    return rows
