"""Business-rule services for Slice B: article PATCH, editor assignment, and status transitions."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.database import connect
from app.schemas import (
    ArticlePatch,
    ArticleResponse,
    SchemaValidationError,
    StatusChange,
)

ALLOWED_STATUS_TRANSITIONS: dict[str, frozenset[str]] = {
    "DRAFT": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}),
    "IN_REVIEW": frozenset({"IN_REVIEW", "PUBLISHED"}),
    "PUBLISHED": frozenset({"PUBLISHED"}),
}

_ARTICLE_COLUMNS = "id, title, draft, status, priority, editor_id, created_at"

_PATCH_ASSIGNMENTS: dict[str, str] = {
    "title": "title = ?",
    "draft": "draft = ?",
    "priority": "priority = ?",
    "editor_id": "editor_id = ?",
}


class ArticleNotFoundError(LookupError):
    """Raised when an article with the requested id does not exist."""

    def __init__(self, article_id: int) -> None:
        super().__init__(f"article {article_id} not found")
        self.article_id = article_id

    def to_detail(self) -> dict[str, str | int]:
        return {"resource": "article", "id": self.article_id}


class ArticleConflictError(ValueError):
    """Raised when a business rule blocks PATCH or status transition."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(reason)
        self.field = field
        self.reason = reason

    def to_detail(self) -> dict[str, str]:
        return {"field": self.field, "reason": self.reason}


def _row_to_article(row: sqlite3.Row) -> ArticleResponse:
    return ArticleResponse(
        id=row["id"],
        title=row["title"],
        draft=row["draft"],
        status=row["status"],
        priority=row["priority"],
        editor_id=row["editor_id"],
        created_at=row["created_at"],
    )


def patch_article(
    db_path: str | Path,
    article_id: int,
    patch: ArticlePatch,
) -> ArticleResponse:
    """Atomically apply validated partial updates to a non-published article."""
    with connect(db_path) as connection:
        row = connection.execute(
            f"SELECT {_ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)

        if row["status"] == "PUBLISHED":
            raise ArticleConflictError("status", "published article cannot be edited")

        if "editor_id" in patch.updates and patch.updates["editor_id"] is not None:
            editor_row = connection.execute(
                "SELECT id FROM editors WHERE id = ?",
                (patch.updates["editor_id"],),
            ).fetchone()
            if editor_row is None:
                raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")

        if all(row[field] == value for field, value in patch.updates.items()):
            return _row_to_article(row)

        assignments: list[str] = []
        parameters: list[str | int | None] = []
        for field, value in patch.updates.items():
            assignments.append(_PATCH_ASSIGNMENTS[field])
            parameters.append(value)
        parameters.append(article_id)

        connection.execute(
            f"UPDATE articles SET {', '.join(assignments)} WHERE id = ?",
            tuple(parameters),
        )
        updated_row = connection.execute(
            f"SELECT {_ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()

    assert updated_row is not None
    return _row_to_article(updated_row)


def change_article_status(
    db_path: str | Path,
    article_id: int,
    change: StatusChange,
) -> ArticleResponse:
    """Validate and apply a status transition within a single SQLite transaction."""
    with connect(db_path) as connection:
        row = connection.execute(
            f"SELECT {_ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)

        current_status = row["status"]
        new_status = change.status

        if new_status == current_status:
            return _row_to_article(row)

        if new_status not in ALLOWED_STATUS_TRANSITIONS[current_status]:
            raise ArticleConflictError(
                "status",
                f"transition from {current_status} to {new_status} is not allowed",
            )

        connection.execute(
            "UPDATE articles SET status = ? WHERE id = ? AND status = ?",
            (new_status, article_id, current_status),
        )
        updated_row = connection.execute(
            f"SELECT {_ARTICLE_COLUMNS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()

    assert updated_row is not None
    return _row_to_article(updated_row)
