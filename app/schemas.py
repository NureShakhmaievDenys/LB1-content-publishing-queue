"""Pydantic schemas and input validation rules."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

ALLOWED_PRIORITIES = ("low", "normal", "high")
ALLOWED_STATUSES = ("DRAFT", "IN_REVIEW", "PUBLISHED")
ALLOWED_EDITOR_IDS = (1, 2)
ARTICLE_CREATE_FIELDS = frozenset({"title", "draft", "priority", "editor_id"})

PriorityLiteral = Literal["low", "normal", "high"]
StatusLiteral = Literal["DRAFT", "IN_REVIEW", "PUBLISHED"]


class SchemaValidationError(ValueError):
    """Structured input validation error mapped to HTTP 422."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason

    def to_detail(self) -> dict[str, str]:
        return {"field": self.field, "reason": self.reason}


class EditorResponse(BaseModel):
    """A record from the fixed editor directory."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str


class ArticleCreate(BaseModel):
    """Validated payload for creating a new article."""

    model_config = ConfigDict(extra="forbid", strict=True)

    title: str
    draft: str = ""
    priority: PriorityLiteral = "normal"
    editor_id: int | None = None


class ArticleResponse(BaseModel):
    """Serialized representation of an article returned by the API."""

    model_config = ConfigDict(extra="forbid")

    id: int
    title: str
    draft: str
    status: StatusLiteral
    priority: PriorityLiteral
    editor_id: int | None
    created_at: str


def validate_positive_id(raw_id: str, field: str = "id") -> int:
    """Validate that a path identifier is a positive integer."""
    if not raw_id.isascii() or not raw_id.isdigit():
        raise SchemaValidationError(field, "must be a positive integer")
    value = int(raw_id)
    if value < 1:
        raise SchemaValidationError(field, "must be a positive integer")
    return value


def validate_article_create(payload: Any) -> ArticleCreate:
    """Validate raw JSON payload for POST /articles according to the API contract."""
    if not isinstance(payload, dict):
        raise SchemaValidationError("request", "body must be a JSON object")

    for key in payload:
        if key not in ARTICLE_CREATE_FIELDS:
            raise SchemaValidationError(str(key), "field is not allowed")

    if "title" not in payload:
        raise SchemaValidationError("title", "field is required")
    raw_title = payload["title"]
    if not isinstance(raw_title, str):
        raise SchemaValidationError("title", "must be a string")
    trimmed_title = raw_title.strip()
    if not (3 <= len(trimmed_title) <= 120):
        raise SchemaValidationError(
            "title", "length must be from 3 to 120 after trim"
        )

    raw_draft = payload.get("draft", "")
    if not isinstance(raw_draft, str):
        raise SchemaValidationError("draft", "must be a string")
    if len(raw_draft) > 5000:
        raise SchemaValidationError("draft", "length must be at most 5000")

    raw_priority = payload.get("priority", "normal")
    if not isinstance(raw_priority, str) or raw_priority not in ALLOWED_PRIORITIES:
        raise SchemaValidationError(
            "priority", "must be one of: low, normal, high"
        )

    raw_editor_id = payload.get("editor_id", None)
    if raw_editor_id is not None:
        if (
            isinstance(raw_editor_id, bool)
            or not isinstance(raw_editor_id, int)
            or raw_editor_id not in ALLOWED_EDITOR_IDS
        ):
            raise SchemaValidationError(
                "editor_id", "must be one of: 1, 2, null"
            )

    return ArticleCreate(
        title=trimmed_title,
        draft=raw_draft,
        priority=raw_priority,
        editor_id=raw_editor_id,
    )
