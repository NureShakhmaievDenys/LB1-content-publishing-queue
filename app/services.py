"""Бізнес-правила сервісу. Кожна функція отримує шлях до SQLite-бази."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

from app.database import connect

# --- Зріз D: фільтри та мікроексперимент ---

ARTICLE_COLUMNS = "id, title, draft, status, priority, editor_id, created_at"


def list_articles(
    db_path: str | Path,
    status: str | None = None,
    priority: str | None = None,
) -> list[dict[str, Any]]:
    """Повертає Article у порядку створення; задані фільтри поєднуються через AND."""
    conditions: list[str] = []
    parameters: list[str] = []
    if status is not None:
        conditions.append("status = ?")
        parameters.append(status)
    if priority is not None:
        conditions.append("priority = ?")
        parameters.append(priority)

    query = f"SELECT {ARTICLE_COLUMNS} FROM articles"
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY id ASC"

    with closing(connect(db_path)) as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]


def matches_priority(article: Mapping[str, Any], value: str | None) -> bool:
    """Чистий предикат фільтра priority: None — не фільтрувати, інакше точний збіг."""
    if value is None:
        return True
    return article["priority"] == value
