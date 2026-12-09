"""Integration tests for Slice A: creating and reading articles."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def _assert_utc_iso8601(timestamp: str) -> None:
    assert timestamp.endswith("Z")
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    assert parsed.tzinfo == timezone.utc


def test_t01_create_article_with_defaults(client: TestClient) -> None:
    response = client.post("/articles", json={"title": "  Новини дня  "})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["title"] == "Новини дня"
    assert body["draft"] == ""
    assert body["status"] == "DRAFT"
    assert body["priority"] == "normal"
    assert body["editor_id"] is None
    _assert_utc_iso8601(body["created_at"])


def test_t01_create_article_with_explicit_fields(client: TestClient) -> None:
    response = client.post(
        "/articles",
        json={
            "title": "Огляд релізу",
            "draft": "Коротка чернетка матеріалу.",
            "priority": "high",
            "editor_id": 2,
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["title"] == "Огляд релізу"
    assert body["draft"] == "Коротка чернетка матеріалу."
    assert body["status"] == "DRAFT"
    assert body["priority"] == "high"
    assert body["editor_id"] == 2
    _assert_utc_iso8601(body["created_at"])


@pytest.mark.parametrize(
    ("raw_title", "expected_title"),
    [
        ("  abc  ", "abc"),
        (" " + ("а" * 120) + " ", "а" * 120),
    ],
)
def test_t02_title_trim_boundaries_valid(
    client: TestClient, raw_title: str, expected_title: str
) -> None:
    response = client.post(
        "/articles",
        json={"title": raw_title, "draft": "d" * 5000, "editor_id": 1},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == expected_title
    assert len(body["draft"]) == 5000
    assert body["editor_id"] == 1


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"title": 123},
        {"title": "   "},
        {"title": "  ні  "},
        {"title": "а" * 121},
    ],
)
def test_t02_invalid_title_returns_422_without_saving(
    client: TestClient, payload: dict[str, object]
) -> None:
    response = client.post("/articles", json=payload)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["field"] == "title"
    assert isinstance(detail["reason"], str) and detail["reason"]
    assert client.get("/articles").json() == []


def test_t03_list_get_by_id_and_persistence_after_restart(tmp_path) -> None:
    db_file = tmp_path / "persistent_articles.db"

    with TestClient(create_app(db_file)) as first_client:
        assert first_client.get("/articles").json() == []

        first = first_client.post(
            "/articles", json={"title": "Перший матеріал", "priority": "low"}
        ).json()
        second = first_client.post(
            "/articles",
            json={
                "title": "Другий матеріал",
                "draft": "Чернетка 2",
                "priority": "high",
                "editor_id": 1,
            },
        ).json()
        third = first_client.post(
            "/articles", json={"title": "Третій матеріал", "editor_id": None}
        ).json()

        listed = first_client.get("/articles")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()] == [1, 2, 3]

        single = first_client.get(f"/articles/{second['id']}")
        assert single.status_code == 200
        assert single.json() == second

    with TestClient(create_app(db_file)) as restarted_client:
        listed_after_restart = restarted_client.get("/articles")
        assert listed_after_restart.status_code == 200
        assert listed_after_restart.json() == [first, second, third]

        fetched_first = restarted_client.get(f"/articles/{first['id']}")
        assert fetched_first.status_code == 200
        assert fetched_first.json() == first


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        ({"title": "Валідна назва", "draft": None}, "draft"),
        ({"title": "Валідна назва", "draft": 42}, "draft"),
        ({"title": "Валідна назва", "draft": "x" * 5001}, "draft"),
        ({"title": "Валідна назва", "priority": "HIGH"}, "priority"),
        ({"title": "Валідна назва", "priority": "urgent"}, "priority"),
        ({"title": "Валідна назва", "priority": None}, "priority"),
        ({"title": "Валідна назва", "editor_id": 0}, "editor_id"),
        ({"title": "Валідна назва", "editor_id": 3}, "editor_id"),
        ({"title": "Валідна назва", "editor_id": True}, "editor_id"),
        ({"title": "Валідна назва", "editor_id": "1"}, "editor_id"),
        ({"title": "Валідна назва", "status": "PUBLISHED"}, "status"),
        ({"title": "Валідна назва", "id": 10}, "id"),
        (
            {
                "title": "Валідна назва",
                "created_at": "2026-11-29T10:15:00Z",
            },
            "created_at",
        ),
        ({"title": "Валідна назва", "extra_field": "nope"}, "extra_field"),
    ],
)
def test_create_article_rejects_invalid_fields_and_keeps_db_unchanged(
    client: TestClient, payload: dict[str, object], expected_field: str
) -> None:
    response = client.post("/articles", json=payload)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["field"] == expected_field
    assert isinstance(detail["reason"], str) and detail["reason"]
    assert client.get("/articles").json() == []


def test_create_article_rejects_non_object_or_malformed_json(
    client: TestClient,
) -> None:
    list_response = client.post("/articles", json=["not", "an", "object"])
    assert list_response.status_code == 422
    assert list_response.json()["detail"]["field"] == "request"

    malformed_response = client.post(
        "/articles",
        content="{malformed",
        headers={"Content-Type": "application/json"},
    )
    assert malformed_response.status_code == 422
    assert malformed_response.json()["detail"]["field"] == "request"


def test_get_article_not_found_returns_404(client: TestClient) -> None:
    response = client.get("/articles/99")

    assert response.status_code == 404
    assert response.json() == {"detail": {"resource": "article", "id": 99}}


@pytest.mark.parametrize("raw_id", ["0", "-1", "abc", "1.5"])
def test_get_article_invalid_id_returns_422(
    client: TestClient, raw_id: str
) -> None:
    response = client.get(f"/articles/{raw_id}")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["field"] == "id"
    assert isinstance(detail["reason"], str) and detail["reason"]
