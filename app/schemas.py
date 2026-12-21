"""Schemas and validation for Mini Content Publishing Queue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from fastapi.exceptions import RequestValidationError
from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

ALLOWED_PRIORITIES = ("low", "normal", "high")
ALLOWED_STATUSES = ("DRAFT", "IN_REVIEW", "PUBLISHED")
ALLOWED_EDITOR_IDS = (1, 2)
ARTICLE_FIELDS = frozenset({"title", "draft", "priority", "editor_id"})
MAX_SQLITE_INT = (1 << 63) - 1

PriorityLiteral = Literal["low", "normal", "high"]
StatusLiteral = Literal["DRAFT", "IN_REVIEW", "PUBLISHED"]
TriageCategoryLiteral = Literal["frontend", "backend", "account", "other"]
TriagePriorityLiteral = Literal["low", "medium", "high"]


class SchemaValidationError(ValueError):
    """Structured input validation error mapped to HTTP 422."""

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
    """Request body schema for POST /articles."""

    model_config = ConfigDict(extra="forbid")

    title: StrictStr
    draft: StrictStr = ""
    priority: PriorityLiteral = "normal"
    editor_id: StrictInt | None = None

    @field_validator("title", mode="before")
    @classmethod
    def check_title(cls, value: Any) -> str:
        return _title(value)

    @field_validator("draft", mode="before")
    @classmethod
    def check_draft(cls, value: Any) -> str:
        return _draft(value)

    @field_validator("priority", mode="before")
    @classmethod
    def check_priority(cls, value: Any) -> PriorityLiteral:
        return _priority(value)

    @field_validator("editor_id", mode="before")
    @classmethod
    def check_editor_id(cls, value: Any) -> int | None:
        return _editor(value)


class ArticlePatchRequest(BaseModel):
    """Request body schema for PATCH /articles/{id}."""

    model_config = ConfigDict(extra="forbid")

    title: StrictStr | None = None
    draft: StrictStr | None = None
    priority: PriorityLiteral | None = None
    editor_id: StrictInt | None = None

    @field_validator("title", mode="before")
    @classmethod
    def check_title(cls, value: Any) -> str:
        if value is None:
            raise ValueError("must not be null")
        return _title(value)

    @field_validator("draft", mode="before")
    @classmethod
    def check_draft(cls, value: Any) -> str:
        if value is None:
            raise ValueError("must not be null")
        return _draft(value)

    @field_validator("priority", mode="before")
    @classmethod
    def check_priority(cls, value: Any) -> PriorityLiteral:
        if value is None:
            raise ValueError("must not be null")
        return _priority(value)

    @field_validator("editor_id", mode="before")
    @classmethod
    def check_editor_id(cls, value: Any) -> int | None:
        return _editor(value)

    @model_validator(mode="after")
    def check_not_empty(self) -> ArticlePatchRequest:
        if not self.model_fields_set:
            raise ValueError("patch body must not be empty")
        return self

    def to_patch(self) -> ArticlePatch:
        updates = {
            name: getattr(self, name)
            for name in ("title", "draft", "priority", "editor_id")
            if name in self.model_fields_set
        }
        return ArticlePatch(updates=updates)


class StatusChangeRequest(BaseModel):
    """Request body schema for PATCH /articles/{id}/status."""

    model_config = ConfigDict(extra="forbid")

    status: StatusLiteral

    @field_validator("status", mode="before")
    @classmethod
    def check_status(cls, value: Any) -> StatusLiteral:
        if not isinstance(value, str) or value not in ALLOWED_STATUSES:
            raise ValueError("must be one of: DRAFT, IN_REVIEW, PUBLISHED")
        return value  # type: ignore[return-value]

    def to_change(self) -> StatusChange:
        return StatusChange(status=self.status)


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
    """Request body schema for POST /articles/{id}/comments."""

    model_config = ConfigDict(extra="forbid")

    author_id: StrictInt
    text: StrictStr

    @field_validator("author_id", mode="before")
    @classmethod
    def known_author(cls, value: Any) -> int:
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value not in ALLOWED_EDITOR_IDS
        ):
            raise ValueError("must be one of: 1, 2")
        return value

    @field_validator("text", mode="before")
    @classmethod
    def nonempty_text(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("must be a string")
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


class TriageSuggestion(BaseModel):
    """Strict, provider-independent recommendation payload."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: TriageCategoryLiteral
    priority: TriagePriorityLiteral
    summary: StrictStr

    @field_validator("summary")
    @classmethod
    def valid_summary(cls, value: str) -> str:
        if not 1 <= len(value) <= 160:
            raise ValueError("length must be from 1 to 160 after trim")
        return value


class TriageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_id: int
    suggestion: TriageSuggestion
    source: Literal["mock", "rule_based"]
    fallback_used: bool
    error_code: Literal["timeout", "invalid_output", "unavailable", "disabled"] | None
    needs_review: bool = True
    selected_card_ids: list[str]
    retrieved_card_ids: list[str]
    provider_calls: int
    latency_ms: int


@dataclass(frozen=True)
class ArticlePatch:
    updates: dict[str, str | int | None]


@dataclass(frozen=True)
class StatusChange:
    status: StatusLiteral


def validate_positive_id(raw_id: str, field: str = "id") -> int:
    """Validate that a path id is a positive signed 64-bit SQLite integer."""
    if not isinstance(raw_id, str) or not raw_id.isascii() or not raw_id.isdigit():
        raise SchemaValidationError(field, "must be a positive integer")
    value = int(raw_id)
    if value < 1 or value > MAX_SQLITE_INT:
        raise SchemaValidationError(
            field, "must be a positive 64-bit integer"
        )
    return value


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


_QUERY_REASONS = {
    "status": "must be one of: DRAFT, IN_REVIEW, PUBLISHED",
    "priority": "must be one of: low, normal, high",
}


def format_validation_error(exc: RequestValidationError) -> dict[str, str]:
    """Convert FastAPI RequestValidationError into contract {'field', 'reason'}."""
    errors = exc.errors()
    if not errors:
        return {"field": "request", "reason": "invalid request"}

    first = errors[0]
    err_type = str(first.get("type", ""))
    loc = tuple(first.get("loc", ()))
    raw_msg = str(first.get("msg", "invalid value"))

    if err_type == "json_invalid":
        return {"field": "request", "reason": "invalid JSON body"}

    if loc in {("body",), ()}:
        if err_type in {"model_type", "dict_type"}:
            return {"field": "request", "reason": "body must be a JSON object"}
        reason = raw_msg.removeprefix("Value error, ")
        return {"field": "request", "reason": reason}

    field = str(loc[-1])
    if err_type == "extra_forbidden":
        return {"field": field, "reason": "field is not allowed"}
    if err_type == "missing":
        return {"field": field, "reason": "field is required"}
    if loc and loc[0] == "query" and field in _QUERY_REASONS:
        return {"field": field, "reason": _QUERY_REASONS[field]}

    reason = raw_msg.removeprefix("Value error, ")
    return {"field": field, "reason": reason}
