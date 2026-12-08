"""Business logic for Mini Content Publishing Queue."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.database import fetch_all_articles, fetch_article_by_id, insert_article
from app.schemas import ArticleCreate, ArticleResponse


class ArticleNotFoundError(LookupError):
    """Domain error raised when an article with the requested id does not exist."""

    def __init__(self, article_id: int) -> None:
        super().__init__(f"Article {article_id} not found")
        self.article_id = article_id

    def to_detail(self) -> dict[str, str | int]:
        return {"resource": "article", "id": self.article_id}


def _utc_now_iso() -> str:
    """Return current UTC timestamp formatted as ISO 8601 with Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def create_article(
    db_path: str | Path, payload: ArticleCreate
) -> ArticleResponse:
    """Create a new article with default status DRAFT and server UTC timestamp."""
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
    """Return all articles sorted by ascending id."""
    records = fetch_all_articles(db_path)
    return [ArticleResponse(**record) for record in records]


def get_article(db_path: str | Path, article_id: int) -> ArticleResponse:
    """Return a single article by id or raise ArticleNotFoundError."""
    record = fetch_article_by_id(db_path, article_id)
    if record is None:
        raise ArticleNotFoundError(article_id)
    return ArticleResponse(**record)
