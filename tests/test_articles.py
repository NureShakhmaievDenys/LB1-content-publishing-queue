"""Тести зрізу D: фільтри GET /articles (T12—T14)."""

from __future__ import annotations

import pytest

from app.database import connect

# Article створюються напряму в тестовій БД, щоб тести не залежали від зрізу A.
SEED = (
    ("Новини дня", "DRAFT", "high"),
    ("Огляд тижня", "DRAFT", "low"),
    ("Інтерв'ю", "IN_REVIEW", "high"),
    ("Репортаж", "PUBLISHED", "normal"),
    ("Колонка", "IN_REVIEW", "normal"),
)


def seed_articles(client, rows=SEED) -> None:
    with connect(client.app.state.db_path) as connection:
        connection.executemany(
            "INSERT INTO articles (title, draft, status, priority, editor_id, "
            "created_at) VALUES (?, '', ?, ?, NULL, '2026-12-08T10:00:00Z')",
            rows,
        )


def titles(response) -> list[str]:
    return [article["title"] for article in response.json()]


def test_list_without_filters_returns_all_in_creation_order(client) -> None:
    seed_articles(client)

    response = client.get("/articles")

    assert response.status_code == 200
    assert titles(response) == [row[0] for row in SEED]
    ids = [article["id"] for article in response.json()]
    assert ids == sorted(ids)
    assert set(response.json()[0]) == {
        "id", "title", "draft", "status", "priority", "editor_id", "created_at",
    }


def test_list_on_empty_queue_returns_empty_list(client) -> None:
    response = client.get("/articles")

    assert response.status_code == 200
    assert response.json() == []


# T12 — фільтр status
def test_filter_by_status(client) -> None:
    seed_articles(client)

    response = client.get("/articles", params={"status": "IN_REVIEW"})

    assert response.status_code == 200
    assert titles(response) == ["Інтерв'ю", "Колонка"]
    assert {a["status"] for a in response.json()} == {"IN_REVIEW"}


# T13 — фільтр priority
def test_filter_by_priority(client) -> None:
    seed_articles(client)

    response = client.get("/articles", params={"priority": "high"})

    assert response.status_code == 200
    assert titles(response) == ["Новини дня", "Інтерв'ю"]
    assert {a["priority"] for a in response.json()} == {"high"}


# T14 — логічне AND і порожній результат
def test_filters_combine_with_and(client) -> None:
    """AC-02-01: лише high-матеріали в DRAFT."""
    seed_articles(client)

    response = client.get("/articles", params={"status": "DRAFT", "priority": "high"})

    assert response.status_code == 200
    assert titles(response) == ["Новини дня"]


def test_filter_without_matches_returns_empty_list(client) -> None:
    """AC-02-02: коректний фільтр без збігів — 200 []."""
    seed_articles(client)

    response = client.get(
        "/articles", params={"status": "PUBLISHED", "priority": "high"}
    )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "params",
    [
        {"status": "draft"},
        {"status": "DONE"},
        {"status": ""},
        {"priority": "HIGH"},
        {"priority": "urgent"},
        {"status": "DRAFT", "priority": "critical"},
    ],
)
def test_invalid_filter_value_returns_422(client, params) -> None:
    seed_articles(client)

    response = client.get("/articles", params=params)

    assert response.status_code == 422


def test_invalid_filter_does_not_change_data(client) -> None:
    seed_articles(client)
    before = client.get("/articles").json()

    client.get("/articles", params={"priority": "HIGH"})

    assert client.get("/articles").json() == before
