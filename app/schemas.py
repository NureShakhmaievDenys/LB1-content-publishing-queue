"""Pydantic response schemas shared by the initial routes."""

from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr, field_validator


class EditorResponse(BaseModel):
    """A record from the fixed editor directory."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str



# --- Зріз C: коментарі (docs/api-contract.md — POST/GET /articles/{id}/comments) ---

COMMENT_TEXT_MAX_LENGTH = 1000
EDITOR_IDS = (1, 2)


class CommentCreate(BaseModel):
    """Тіло POST /articles/{id}/comments; серверні поля передавати заборонено."""

    model_config = ConfigDict(extra="forbid")

    author_id: StrictInt
    text: StrictStr

    @field_validator("author_id")
    @classmethod
    def author_must_be_known_editor(cls, value: int) -> int:
        if value not in EDITOR_IDS:
            raise ValueError("must be one of: 1, 2")
        return value

    @field_validator("text")
    @classmethod
    def text_length_after_trim(cls, value: str) -> str:
        stripped = value.strip()
        if not 1 <= len(stripped) <= COMMENT_TEXT_MAX_LENGTH:
            raise ValueError("length must be from 1 to 1000 after trim")
        return stripped


class CommentResponse(BaseModel):
    """Comment у форматі docs/api-contract.md."""

    id: int
    article_id: int
    author_id: int
    text: str
    created_at: str
