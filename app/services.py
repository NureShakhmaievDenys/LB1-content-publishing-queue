"""Бізнес-правила сервісу. Кожна функція отримує шлях до SQLite-бази."""

from __future__ import annotations

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.database import connect


class ArticleNotFoundError(Exception):
    """Article із заданим id не існує."""

    def __init__(self, article_id: int) -> None:
        super().__init__(article_id)
        self.article_id = article_id


def utc_now() -> str:
    """Поточний час у форматі ISO 8601 UTC, напр. 2026-11-29T10:20:00Z."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Зріз C: коментарі ---


def _ensure_article_exists(connection: Any, article_id: int) -> None:
    row = connection.execute(
        "SELECT 1 FROM articles WHERE id = ?", (article_id,)
    ).fetchone()
    if row is None:
        raise ArticleNotFoundError(article_id)


def create_comment(
    db_path: str | Path, article_id: int, author_id: int, text: str
) -> dict[str, Any]:
    """Додає коментар до наявного Article будь-якого статусу в одній транзакції."""
    with closing(connect(db_path)) as connection, connection:
        _ensure_article_exists(connection, article_id)
        created_at = utc_now()
        cursor = connection.execute(
            "INSERT INTO comments (article_id, author_id, text, created_at) "
            "VALUES (?, ?, ?, ?)",
            (article_id, author_id, text, created_at),
        )
        return {
            "id": cursor.lastrowid,
            "article_id": article_id,
            "author_id": author_id,
            "text": text,
            "created_at": created_at,
        }


def list_comments(db_path: str | Path, article_id: int) -> list[dict[str, Any]]:
    """Повертає коментарі наявного Article у порядку створення (за зростанням id)."""
    with closing(connect(db_path)) as connection:
        _ensure_article_exists(connection, article_id)
        rows = connection.execute(
            "SELECT id, article_id, author_id, text, created_at FROM comments "
            "WHERE article_id = ? ORDER BY id ASC",
            (article_id,),
        ).fetchall()
    return [dict(row) for row in rows]
