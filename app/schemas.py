"""Schemas and validation for the publishing queue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr, field_validator

ALLOWED_PRIORITIES = ("low", "normal", "high")
ALLOWED_STATUSES = ("DRAFT", "IN_REVIEW", "PUBLISHED")
ALLOWED_EDITOR_IDS = (1, 2)
ARTICLE_FIELDS = frozenset({"title", "draft", "priority", "editor_id"})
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


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author_id: StrictInt
    text: StrictStr

    @field_validator("author_id")
    @classmethod
    def known_author(cls, value: int) -> int:
        if value not in ALLOWED_EDITOR_IDS:
            raise ValueError("must be one of: 1, 2")
        return value

    @field_validator("text")
    @classmethod
    def nonempty_text(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= 1000:
            raise ValueError("length must be from 1 to 1000 after trim")
        return value


class CommentResponse(BaseModel):
    id: int
    article_id: int
    author_id: int
    text: str
    created_at: str


@dataclass(frozen=True)
class ArticlePatch:
    updates: dict[str, str | int | None]


@dataclass(frozen=True)
class StatusChange:
    status: StatusLiteral


def validate_positive_id(raw_id: str, field: str = "id") -> int:
    if not isinstance(raw_id, str) or not raw_id.isascii() or not raw_id.isdigit() or int(raw_id) < 1:
        raise SchemaValidationError(field, "must be a positive integer")
    return int(raw_id)


def _payload(value: object, allowed: frozenset[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SchemaValidationError("request", "body must be a JSON object")
    for key in value:
        if key not in allowed:
            raise SchemaValidationError(str(key), "field is not allowed")
    return value


def _title(value: object) -> str:
    if not isinstance(value, str):
        raise SchemaValidationError("title", "must be a string")
    value = value.strip()
    if not 3 <= len(value) <= 120:
        raise SchemaValidationError("title", "length must be from 3 to 120 after trim")
    return value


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


def _editor(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value not in ALLOWED_EDITOR_IDS:
        raise SchemaValidationError("editor_id", "must be one of: 1, 2, null")
    return value


def validate_article_create(value: object) -> ArticleCreate:
    data = _payload(value, ARTICLE_FIELDS)
    if "title" not in data:
        raise SchemaValidationError("title", "field is required")
    return ArticleCreate(
        title=_title(data["title"]),
        draft=_draft(data.get("draft", "")),
        priority=_priority(data.get("priority", "normal")),
        editor_id=_editor(data.get("editor_id")),
    )


def validate_article_patch(value: object) -> ArticlePatch:
    data = _payload(value, ARTICLE_FIELDS)
    if not data:
        raise SchemaValidationError("request", "patch body must not be empty")
    updates: dict[str, str | int | None] = {}
    for name, validator in (("title", _title), ("draft", _draft), ("priority", _priority)):
        if name in data:
            if data[name] is None:
                raise SchemaValidationError(name, "must not be null")
            updates[name] = validator(data[name])
    if "editor_id" in data:
        updates["editor_id"] = _editor(data["editor_id"])
    return ArticlePatch(updates=updates)


def validate_status_change(value: object) -> StatusChange:
    data = _payload(value, frozenset({"status"}))
    if "status" not in data:
        raise SchemaValidationError("status", "field is required")
    result = data["status"]
    if not isinstance(result, str) or result not in ALLOWED_STATUSES:
        raise SchemaValidationError("status", "must be one of: DRAFT, IN_REVIEW, PUBLISHED")
    return StatusChange(status=result)  # type: ignore[arg-type]
