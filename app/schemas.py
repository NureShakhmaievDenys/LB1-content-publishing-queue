"""Schemas and validation for article operations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

ALLOWED_PRIORITIES = ("low", "normal", "high")
ALLOWED_STATUSES = ("DRAFT", "IN_REVIEW", "PUBLISHED")
ALLOWED_EDITOR_IDS = (1, 2)
ARTICLE_CREATE_FIELDS = frozenset({"title", "draft", "priority", "editor_id"})
PATCH_ALLOWED_FIELDS = ARTICLE_CREATE_FIELDS
PriorityLiteral = Literal["low", "normal", "high"]
StatusLiteral = Literal["DRAFT", "IN_REVIEW", "PUBLISHED"]


class SchemaValidationError(ValueError):
    def __init__(self, field: str, reason: str) -> None:
        super().__init__(reason)
        self.field, self.reason = field, reason

    def to_detail(self) -> dict[str, str]:
        return {"field": self.field, "reason": self.reason}


class EditorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    name: str


class ArticleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str
    draft: str = ""
    priority: PriorityLiteral = "normal"
    editor_id: int | None = None


class ArticleResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    title: str
    draft: str
    status: StatusLiteral
    priority: PriorityLiteral
    editor_id: int | None
    created_at: str


@dataclass(frozen=True)
class ArticlePatch:
    updates: dict[str, str | int | None]


@dataclass(frozen=True)
class StatusChange:
    status: StatusLiteral


def validate_positive_id(raw_id: str, field: str = "id") -> int:
    if not isinstance(raw_id, str) or not raw_id.isascii() or not raw_id.isdigit():
        raise SchemaValidationError(field, "must be a positive integer")
    value = int(raw_id)
    if value < 1:
        raise SchemaValidationError(field, "must be a positive integer")
    return value


def _only_allowed(payload: object, allowed: frozenset[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise SchemaValidationError("request", "body must be a JSON object")
    for key in payload:
        if key not in allowed:
            raise SchemaValidationError(str(key), "field is not allowed")
    return payload


def _title(value: object) -> str:
    if not isinstance(value, str):
        raise SchemaValidationError("title", "must be a string")
    result = value.strip()
    if not 3 <= len(result) <= 120:
        raise SchemaValidationError("title", "length must be from 3 to 120 after trim")
    return result


def _draft(value: object) -> str:
    if not isinstance(value, str):
        raise SchemaValidationError("draft", "must be a string")
    if len(value) > 5000:
        raise SchemaValidationError("draft", "length must be at most 5000")
    return value


def _priority(value: object) -> PriorityLiteral:
    if not isinstance(value, str) or value not in ALLOWED_PRIORITIES:
        raise SchemaValidationError("priority", "must be one of: low, normal, high")
    return value  # type: ignore[return-value]


def _editor_id(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value not in ALLOWED_EDITOR_IDS:
        raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")
    return value


def validate_article_create(payload: object) -> ArticleCreate:
    payload = _only_allowed(payload, ARTICLE_CREATE_FIELDS)
    if "title" not in payload:
        raise SchemaValidationError("title", "field is required")
    return ArticleCreate(
        title=_title(payload["title"]),
        draft=_draft(payload.get("draft", "")),
        priority=_priority(payload.get("priority", "normal")),
        editor_id=_editor_id(payload.get("editor_id")),
    )


def validate_article_patch(payload: object) -> ArticlePatch:
    payload = _only_allowed(payload, PATCH_ALLOWED_FIELDS)
    if not payload:
        raise SchemaValidationError("request", "patch body must not be empty")
    updates: dict[str, str | int | None] = {}
    if "title" in payload:
        if payload["title"] is None:
            raise SchemaValidationError("title", "must not be null")
        updates["title"] = _title(payload["title"])
    if "draft" in payload:
        if payload["draft"] is None:
            raise SchemaValidationError("draft", "must not be null")
        updates["draft"] = _draft(payload["draft"])
    if "priority" in payload:
        if payload["priority"] is None:
            raise SchemaValidationError("priority", "must not be null")
        updates["priority"] = _priority(payload["priority"])
    if "editor_id" in payload:
        updates["editor_id"] = _editor_id(payload["editor_id"])
    return ArticlePatch(updates)


def validate_status_change(payload: object) -> StatusChange:
    payload = _only_allowed(payload, frozenset({"status"}))
    if "status" not in payload:
        raise SchemaValidationError("status", "field is required")
    value = payload["status"]
    if not isinstance(value, str) or value not in ALLOWED_STATUSES:
        raise SchemaValidationError("status", "must be one of: DRAFT, IN_REVIEW, PUBLISHED")
    return StatusChange(value)  # type: ignore[arg-type]
