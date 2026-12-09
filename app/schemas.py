"""Pydantic response schemas and input validators for Mini Content Publishing Queue."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

ALLOWED_PRIORITIES = ("low", "normal", "high")
ALLOWED_STATUSES = ("DRAFT", "IN_REVIEW", "PUBLISHED")
ALLOWED_EDITOR_IDS = (1, 2)
PATCH_ALLOWED_FIELDS = frozenset({"title", "draft", "priority", "editor_id"})


class SchemaValidationError(ValueError):
    """Structured validation error matching the API contract detail shape."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(reason)
        self.field = field
        self.reason = reason

    def to_detail(self) -> dict[str, str]:
        return {"field": self.field, "reason": self.reason}


class EditorResponse(BaseModel):
    """A record from the fixed editor directory."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str


class ArticleResponse(BaseModel):
    """Serialized representation of an Article."""

    model_config = ConfigDict(extra="forbid")

    id: int
    title: str
    draft: str
    status: str
    priority: str
    editor_id: int | None
    created_at: str


@dataclass(frozen=True)
class ArticlePatch:
    """Validated partial update payload containing only provided fields."""

    updates: dict[str, str | int | None]


@dataclass(frozen=True)
class StatusChange:
    """Validated status transition payload."""

    status: str


def validate_positive_id(raw_id: str, field: str = "id") -> int:
    """Validate that a path identifier is a positive base-10 integer."""
    if not isinstance(raw_id, str) or not raw_id.isascii() or not raw_id.isdigit():
        raise SchemaValidationError(field, "must be a positive integer")
    value = int(raw_id)
    if value <= 0:
        raise SchemaValidationError(field, "must be a positive integer")
    return value


def validate_article_patch(payload: object) -> ArticlePatch:
    """Validate PATCH /articles/{id} body strictly before any database write."""
    if not isinstance(payload, dict):
        raise SchemaValidationError("request", "body must be a JSON object")
    if not payload:
        raise SchemaValidationError("request", "patch body must not be empty")

    for key in payload:
        if key not in PATCH_ALLOWED_FIELDS:
            raise SchemaValidationError(str(key), "field is not allowed")

    updates: dict[str, str | int | None] = {}

    if "title" in payload:
        raw_title = payload["title"]
        if raw_title is None:
            raise SchemaValidationError("title", "must not be null")
        if not isinstance(raw_title, str):
            raise SchemaValidationError("title", "must be a string")
        trimmed_title = raw_title.strip()
        if not (3 <= len(trimmed_title) <= 120):
            raise SchemaValidationError(
                "title", "length must be from 3 to 120 after trim"
            )
        updates["title"] = trimmed_title

    if "draft" in payload:
        raw_draft = payload["draft"]
        if raw_draft is None:
            raise SchemaValidationError("draft", "must not be null")
        if not isinstance(raw_draft, str):
            raise SchemaValidationError("draft", "must be a string")
        if len(raw_draft) > 5000:
            raise SchemaValidationError("draft", "length must be at most 5000")
        updates["draft"] = raw_draft

    if "priority" in payload:
        raw_priority = payload["priority"]
        if raw_priority is None:
            raise SchemaValidationError("priority", "must not be null")
        if not isinstance(raw_priority, str) or raw_priority not in ALLOWED_PRIORITIES:
            raise SchemaValidationError(
                "priority", "must be one of: low, normal, high"
            )
        updates["priority"] = raw_priority

    if "editor_id" in payload:
        raw_editor_id = payload["editor_id"]
        if raw_editor_id is None:
            updates["editor_id"] = None
        elif (
            isinstance(raw_editor_id, bool)
            or not isinstance(raw_editor_id, int)
            or raw_editor_id not in ALLOWED_EDITOR_IDS
        ):
            raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")
        else:
            updates["editor_id"] = raw_editor_id

    return ArticlePatch(updates=updates)


def validate_status_change(payload: object) -> StatusChange:
    """Validate PATCH /articles/{id}/status body requiring only the status field."""
    if not isinstance(payload, dict):
        raise SchemaValidationError("request", "body must be a JSON object")

    for key in payload:
        if key != "status":
            raise SchemaValidationError(str(key), "field is not allowed")

    if "status" not in payload:
        raise SchemaValidationError("status", "field is required")

    raw_status = payload["status"]
    if not isinstance(raw_status, str) or raw_status not in ALLOWED_STATUSES:
        raise SchemaValidationError(
            "status", "must be one of: DRAFT, IN_REVIEW, PUBLISHED"
        )

    return StatusChange(status=raw_status)


