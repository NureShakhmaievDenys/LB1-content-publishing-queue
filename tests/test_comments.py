"""Зріз C: коментарі до Article (FR-06, US-06; сценарії T08—T11)."""

from __future__ import annotations

import re
from contextlib import closing

import pytest

from app.database import connect

UTC_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def insert_article(client, status: str = "DRAFT") -> int:
    """Створює Article напряму в тестовій БД, щоб зріз C не залежав від зрізу A."""
    with closing(connect(client.app.state.db_path)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO articles (title, draft, status, priority, editor_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("Тестовий матеріал", "", status, "normal", None, "2026-12-08T10:00:00Z"),
        )
        return cursor.lastrowid


def comment_count(client) -> int:
    with closing(connect(client.app.state.db_path)) as connection:
        return connection.execute("SELECT COUNT(*) FROM comments").fetchone()[0]


# T08 — валідний коментар і порядок (AC-06-01)


def test_create_comment_with_author(client) -> None:
    article_id = insert_article(client)

    response = client.post(
        f"/articles/{article_id}/comments",
        json={"author_id": 1, "text": "  Потрібно додати джерело.  "},
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "article_id", "author_id", "text", "created_at"}
    assert isinstance(body["id"], int) and body["id"] > 0
    assert body["article_id"] == article_id
    assert body["author_id"] == 1
    assert body["text"] == "Потрібно додати джерело."
    assert UTC_PATTERN.match(body["created_at"])


def test_comments_are_listed_in_creation_order(client) -> None:
    article_id = insert_article(client)
    other_article_id = insert_article(client)
    first = client.post(
        f"/articles/{article_id}/comments", json={"author_id": 1, "text": "Перший"}
    ).json()
    client.post(
        f"/articles/{other_article_id}/comments",
        json={"author_id": 1, "text": "Чужий"},
    )
    second = client.post(
        f"/articles/{article_id}/comments", json={"author_id": 2, "text": "Другий"}
    ).json()

    response = client.get(f"/articles/{article_id}/comments")

    assert response.status_code == 200
    assert response.json() == [first, second]


def test_list_comments_of_article_without_comments_is_empty(client) -> None:
    article_id = insert_article(client)

    response = client.get(f"/articles/{article_id}/comments")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("length", [1, 1000])
def test_comment_text_length_boundaries_are_accepted(client, length: int) -> None:
    article_id = insert_article(client)

    response = client.post(
        f"/articles/{article_id}/comments", json={"author_id": 2, "text": "x" * length}
    )

    assert response.status_code == 201
    assert len(response.json()["text"]) == length


# T09 — невалідне тіло: 422 і жодного запису (AC-06-02)


def _assert_validation_detail(response, expected_field: str) -> None:
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["field"] == expected_field
    assert isinstance(detail["reason"], str) and detail["reason"]


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_reject_blank_comment(client, text: str) -> None:
    article_id = insert_article(client)

    response = client.post(
        f"/articles/{article_id}/comments", json={"author_id": 1, "text": text}
    )

    _assert_validation_detail(response, "text")
    assert comment_count(client) == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"author_id": 1, "text": "x" * 1001},
        {"author_id": 1, "text": " " + "x" * 1001 + " "},
        {"author_id": 1, "text": 123},
        {"author_id": 1, "text": None},
        {"author_id": 1},
    ],
    ids=["too-long", "too-long-after-trim", "not-string", "null", "missing"],
)
def test_reject_invalid_comment_text(client, payload: dict) -> None:
    article_id = insert_article(client)

    response = client.post(f"/articles/{article_id}/comments", json=payload)

    _assert_validation_detail(response, "text")
    assert comment_count(client) == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"author_id": 3, "text": "Коментар"},
        {"author_id": 0, "text": "Коментар"},
        {"author_id": -1, "text": "Коментар"},
        {"author_id": None, "text": "Коментар"},
        {"author_id": "1", "text": "Коментар"},
        {"author_id": True, "text": "Коментар"},
        {"author_id": 1.0, "text": "Коментар"},
        {"text": "Коментар"},
    ],
    ids=["unknown", "zero", "negative", "null", "string", "bool", "float", "missing"],
)
def test_reject_invalid_author_id(client, payload: dict) -> None:
    article_id = insert_article(client)

    response = client.post(f"/articles/{article_id}/comments", json=payload)

    _assert_validation_detail(response, "author_id")
    assert comment_count(client) == 0


@pytest.mark.parametrize(
    "extra",
    [
        {"id": 5},
        {"article_id": 1},
        {"created_at": "2026-12-08T10:00:00Z"},
        {"rating": 5},
    ],
    ids=["id", "article_id", "created_at", "unknown"],
)
def test_reject_server_or_unknown_fields(client, extra: dict) -> None:
    article_id = insert_article(client)

    response = client.post(
        f"/articles/{article_id}/comments",
        json={"author_id": 1, "text": "Коментар", **extra},
    )

    expected_field = next(iter(extra))
    _assert_validation_detail(response, expected_field)
    assert comment_count(client) == 0


# T10 — відсутній Article і невалідний id


def test_comment_to_missing_article_returns_404(client) -> None:
    response = client.post(
        "/articles/999/comments", json={"author_id": 1, "text": "Коментар"}
    )

    assert response.status_code == 404
    assert response.json() == {"detail": {"resource": "article", "id": 999}}
    assert comment_count(client) == 0


def test_list_comments_of_missing_article_returns_404(client) -> None:
    response = client.get("/articles/999/comments")

    assert response.status_code == 404
    assert response.json() == {"detail": {"resource": "article", "id": 999}}


@pytest.mark.parametrize(
    "article_id",
    ["0", "-1", "abc", "1.5", "9223372036854775808"],
)
def test_invalid_article_id_returns_422(client, article_id: str) -> None:
    post = client.post(
        f"/articles/{article_id}/comments", json={"author_id": 1, "text": "Коментар"}
    )
    get = client.get(f"/articles/{article_id}/comments")

    _assert_validation_detail(post, "id")
    _assert_validation_detail(get, "id")


def test_invalid_body_is_checked_before_article_existence(client) -> None:
    """Порядок перевірок із requirements.md 5.4: спочатку 422, потім 404."""
    response = client.post("/articles/999/comments", json={"author_id": 3, "text": ""})

    _assert_validation_detail(response, "author_id")


# T11 — коментування PUBLISHED дозволено


def test_comment_to_published_article_is_allowed(client) -> None:
    article_id = insert_article(client, status="PUBLISHED")

    response = client.post(
        f"/articles/{article_id}/comments",
        json={"author_id": 2, "text": "Опубліковано, але є зауваження."},
    )

    assert response.status_code == 201
    assert client.get(f"/articles/{article_id}/comments").json() == [response.json()]
