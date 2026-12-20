"""Tests for Slice B: article PATCH, editor assignment, atomicity, and status transitions."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import connect
from app.main import create_app


def _seed_article(
    db_path: Path,
    *,
    title: str = "Initial headline",
    draft: str = "Initial draft body.",
    status: str = "DRAFT",
    priority: str = "normal",
    editor_id: int | None = None,
    created_at: str = "2026-12-09T10:00:00Z",
) -> int:
    """Insert an article directly into the isolated test database."""
    with connect(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO articles (title, draft, status, priority, editor_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title, draft, status, priority, editor_id, created_at),
        )
        article_id = cursor.lastrowid
    assert article_id is not None
    return int(article_id)


def _fetch_article(db_path: Path, article_id: int) -> dict[str, str | int | None]:
    """Read an article row from the test database as a plain dict."""
    with connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT id, title, draft, status, priority, editor_id, created_at
            FROM articles
            WHERE id = ?
            """,
            (article_id,),
        ).fetchone()
    assert row is not None
    return dict(row)


# --- T04: Omitted fields and partial PATCH ---


def test_patch_updates_only_provided_fields_and_preserves_others(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(
        db_path,
        title="Morning briefing",
        draft="Keep this draft",
        status="DRAFT",
        priority="normal",
        editor_id=1,
    )

    response = client.patch(f"/articles/{article_id}", json={"priority": "high"})

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "id": article_id,
        "title": "Morning briefing",
        "draft": "Keep this draft",
        "status": "DRAFT",
        "priority": "high",
        "editor_id": 1,
        "created_at": "2026-12-09T10:00:00Z",
    }
    assert _fetch_article(db_path, article_id) == body


def test_patch_trims_title_and_allows_empty_draft_and_in_review(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status="IN_REVIEW", draft="Old text")

    response = client.patch(
        f"/articles/{article_id}",
        json={"title": "   Updated title   ", "draft": ""},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Updated title"
    assert body["draft"] == ""
    assert body["status"] == "IN_REVIEW"


@pytest.mark.parametrize("valid_title", ["abc", "x" * 120])
def test_patch_accepts_title_length_boundaries(client, valid_title: str) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path)

    response = client.patch(f"/articles/{article_id}", json={"title": valid_title})

    assert response.status_code == 200
    assert response.json()["title"] == valid_title


@pytest.mark.parametrize("invalid_title", ["  ab  ", "x" * 121, 123])
def test_patch_rejects_invalid_title(client, invalid_title: object) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path)
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json={"title": invalid_title})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "title"
    assert _fetch_article(db_path, article_id) == before


def test_patch_rejects_draft_longer_than_5000_chars(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path)
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json={"draft": "a" * 5001})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "draft"
    assert _fetch_article(db_path, article_id) == before


def test_patch_with_same_value_is_200_and_persists_across_restart(tmp_path) -> None:
    db_path = tmp_path / "restart.db"
    app = create_app(db_path)
    article_id = _seed_article(db_path, priority="low", editor_id=2)

    with TestClient(app) as client:
        same_resp = client.patch(f"/articles/{article_id}", json={"priority": "low"})
        assert same_resp.status_code == 200
        assert same_resp.json()["priority"] == "low"

        update_resp = client.patch(f"/articles/{article_id}", json={"priority": "high"})
        assert update_resp.status_code == 200

    restarted_app = create_app(db_path)
    with TestClient(restarted_app) as restarted_client:
        assert _fetch_article(restarted_client.app.state.db_path, article_id)["priority"] == "high"


# --- T05: Editor assignment, editor_id: null, null rules, empty/unknown fields ---


def test_patch_assigns_and_unassigns_editor(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, editor_id=None)

    assign_resp = client.patch(f"/articles/{article_id}", json={"editor_id": 2})
    assert assign_resp.status_code == 200
    assert assign_resp.json()["editor_id"] == 2

    unassign_resp = client.patch(f"/articles/{article_id}", json={"editor_id": None})
    assert unassign_resp.status_code == 200
    assert unassign_resp.json()["editor_id"] is None
    assert _fetch_article(db_path, article_id)["editor_id"] is None


@pytest.mark.parametrize("bad_editor_id", [99, 0, -1, "1", True, False])
def test_patch_rejects_unknown_or_invalid_editor_id(client, bad_editor_id: object) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, editor_id=1)
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json={"editor_id": bad_editor_id})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "editor_id"
    assert _fetch_article(db_path, article_id) == before


@pytest.mark.parametrize("non_nullable_field", ["title", "draft", "priority"])
def test_patch_rejects_null_for_non_nullable_fields(client, non_nullable_field: str) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path)
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json={non_nullable_field: None})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == non_nullable_field
    assert _fetch_article(db_path, article_id) == before


def test_patch_rejects_empty_body(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path)
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json={})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "request"
    assert _fetch_article(db_path, article_id) == before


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
        ({"status": "PUBLISHED"}, "status"),
        ({"id": 5}, "id"),
        ({"created_at": "2026-12-09T12:00:00Z"}, "created_at"),
        ({"tag": "news"}, "tag"),
        ({"priority": "HIGH"}, "priority"),
    ],
)
def test_patch_rejects_unknown_forbidden_or_case_mismatched_fields(
    client, payload: dict[str, object], expected_field: str
) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path)
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == expected_field
    assert _fetch_article(db_path, article_id) == before


@pytest.mark.parametrize("raw_id", ["0", "-3", "abc"])
def test_patch_rejects_invalid_path_id(client, raw_id: str) -> None:
    response = client.patch(f"/articles/{raw_id}", json={"priority": "high"})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "id"


# --- T06: PATCH atomicity, 404, 409 for PUBLISHED, and 422 -> 404 -> 409 precedence ---


def test_patch_is_atomic_when_one_field_is_invalid(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, title="Original title", editor_id=1)
    before = _fetch_article(db_path, article_id)

    response = client.patch(
        f"/articles/{article_id}",
        json={"title": "Valid new title", "editor_id": 99},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "editor_id"
    assert _fetch_article(db_path, article_id) == before


def test_patch_published_article_returns_409_without_mutating_db(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status="PUBLISHED", title="Final release")
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}", json={"title": "Attempted edit"})

    assert response.status_code == 409
    assert response.json()["detail"]["field"] == "status"
    assert _fetch_article(db_path, article_id) == before


def test_patch_missing_article_returns_404_and_invalid_body_returns_422_first(client) -> None:
    not_found = client.patch("/articles/999", json={"priority": "high"})
    assert not_found.status_code == 404
    assert not_found.json()["detail"] == {"resource": "article", "id": 999}

    invalid_first = client.patch("/articles/999", json={"priority": "urgent"})
    assert invalid_first.status_code == 422
    assert invalid_first.json()["detail"]["field"] == "priority"


def test_patch_invalid_body_on_published_article_returns_422_before_409(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status="PUBLISHED")

    response = client.patch(f"/articles/{article_id}", json={"priority": "INVALID"})

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "priority"


# --- T07: 3x3 status transition matrix, no-op, validation, 404, 409 ---


@pytest.mark.parametrize(
    ("current_status", "new_status", "expected_code"),
    [
        ("DRAFT", "DRAFT", 200),
        ("DRAFT", "IN_REVIEW", 200),
        ("DRAFT", "PUBLISHED", 200),
        ("IN_REVIEW", "DRAFT", 409),
        ("IN_REVIEW", "IN_REVIEW", 200),
        ("IN_REVIEW", "PUBLISHED", 200),
        ("PUBLISHED", "DRAFT", 409),
        ("PUBLISHED", "IN_REVIEW", 409),
        ("PUBLISHED", "PUBLISHED", 200),
    ],
)
def test_status_transition_matrix_3x3(
    client,
    current_status: str,
    new_status: str,
    expected_code: int,
) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(
        db_path,
        title="Matrix article",
        draft="Body stays intact",
        status=current_status,
        priority="high",
        editor_id=2,
    )
    before = _fetch_article(db_path, article_id)

    response = client.patch(
        f"/articles/{article_id}/status",
        json={"status": new_status},
    )

    assert response.status_code == expected_code
    if expected_code == 200:
        body = response.json()
        assert body["status"] == new_status
        assert body["title"] == before["title"]
        assert body["draft"] == before["draft"]
        assert body["priority"] == before["priority"]
        assert body["editor_id"] == before["editor_id"]
        assert body["created_at"] == before["created_at"]
        assert _fetch_article(db_path, article_id)["status"] == new_status
    else:
        assert response.json()["detail"] == {
            "field": "status",
            "reason": f"transition from {current_status} to {new_status} is not allowed",
        }
        assert _fetch_article(db_path, article_id) == before


@pytest.mark.parametrize("same_status", ["DRAFT", "IN_REVIEW", "PUBLISHED"])
def test_status_noop_does_not_write_to_database(client, same_status: str) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status=same_status)

    with connect(db_path) as connection:
        connection.execute(
            """
            CREATE TRIGGER prevent_noop_update
            BEFORE UPDATE ON articles
            BEGIN
                SELECT RAISE(ABORT, 'unexpected database write on no-op');
            END;
            """
        )

    response = client.patch(
        f"/articles/{article_id}/status",
        json={"status": same_status},
    )

    assert response.status_code == 200
    assert response.json()["status"] == same_status


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        ({}, "status"),
        ({"status": None}, "status"),
        ({"status": "draft"}, "status"),
        ({"status": "ARCHIVED"}, "status"),
        ({"status": "IN_REVIEW", "priority": "high"}, "priority"),
    ],
)
def test_status_change_rejects_invalid_payloads(
    client, payload: dict[str, object], expected_field: str
) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status="DRAFT")
    before = _fetch_article(db_path, article_id)

    response = client.patch(f"/articles/{article_id}/status", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"]["field"] == expected_field
    assert _fetch_article(db_path, article_id) == before


def test_status_change_404_and_invalid_path_or_body_precedence(client) -> None:
    bad_id = client.patch("/articles/0/status", json={"status": "IN_REVIEW"})
    assert bad_id.status_code == 422
    assert bad_id.json()["detail"]["field"] == "id"

    bad_body_first = client.patch("/articles/999/status", json={"status": "WRONG"})
    assert bad_body_first.status_code == 422
    assert bad_body_first.json()["detail"]["field"] == "status"

    missing = client.patch("/articles/999/status", json={"status": "IN_REVIEW"})
    assert missing.status_code == 404
    assert missing.json()["detail"] == {"resource": "article", "id": 999}


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        ({}, "title"),
        ({"title": None}, "title"),
        ({"title": 123}, "title"),
        ({"title": "  ні  "}, "title"),
        ({"title": "а" * 121}, "title"),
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


@pytest.mark.parametrize(
    "raw_id",
    ["0", "-1", "abc", "1.5", "9223372036854775808", "999999999999999999999999"],
)
def test_get_article_invalid_id_returns_422(
    client: TestClient, raw_id: str
) -> None:
    response = client.get(f"/articles/{raw_id}")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["field"] == "id"
    assert isinstance(detail["reason"], str) and detail["reason"]
# Article створюються напряму в тестовій БД.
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
    ("params", "expected_field"),
    [
        ({"status": "draft"}, "status"),
        ({"status": "DONE"}, "status"),
        ({"status": ""}, "status"),
        ({"priority": "HIGH"}, "priority"),
        ({"priority": "urgent"}, "priority"),
        ({"status": "DRAFT", "priority": "critical"}, "priority"),
    ],
)
def test_invalid_filter_value_returns_422(
    client, params, expected_field: str
) -> None:
    seed_articles(client)

    response = client.get("/articles", params=params)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["field"] == expected_field
    assert isinstance(detail["reason"], str) and detail["reason"]


def test_invalid_filter_does_not_change_data(client) -> None:
    seed_articles(client)
    before = client.get("/articles").json()

    client.get("/articles", params={"priority": "HIGH"})

    assert client.get("/articles").json() == before


def test_openapi_documents_all_write_request_bodies(client) -> None:
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]

    for path, method in (
        ("/articles", "post"),
        ("/articles/{id}", "patch"),
        ("/articles/{id}/status", "patch"),
        ("/articles/{id}/comments", "post"),
    ):
        operation = paths[path][method]
        assert "requestBody" in operation
        content = operation["requestBody"]["content"]["application/json"]
        assert "schema" in content


def test_status_change_uses_single_begin_immediate_transaction(
    client, monkeypatch
) -> None:
    import sqlite3 as real_sqlite3

    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status="DRAFT")
    statements: list[str] = []

    class TracingConnection(real_sqlite3.Connection):
        def execute(self, sql, parameters=()):
            statements.append(sql.strip().split()[0].upper() + ":" + " ".join(sql.split()[:3]))
            return super().execute(sql, parameters)

    real_connect = real_sqlite3.connect

    def tracing_connect(*args, **kwargs):
        kwargs["factory"] = TracingConnection
        return real_connect(*args, **kwargs)

    monkeypatch.setattr("app.database.sqlite3.connect", tracing_connect)

    response = client.patch(
        f"/articles/{article_id}/status", json={"status": "IN_REVIEW"}
    )

    assert response.status_code == 200
    begin_idx = next(i for i, s in enumerate(statements) if s.startswith("BEGIN:"))
    select_idx = next(i for i, s in enumerate(statements) if s.startswith("SELECT:"))
    update_idx = next(i for i, s in enumerate(statements) if s.startswith("UPDATE:"))
    commit_idx = next(i for i, s in enumerate(statements) if s.startswith("COMMIT:"))
    assert begin_idx < select_idx < update_idx < commit_idx


def test_unassign_editor_on_published_article_returns_409(client) -> None:
    db_path = client.app.state.db_path
    article_id = _seed_article(db_path, status="PUBLISHED", editor_id=1)

    response = client.patch(f"/articles/{article_id}", json={"editor_id": None})

    assert response.status_code == 409
    assert response.json()["detail"]["field"] == "status"
    assert _fetch_article(db_path, article_id)["editor_id"] == 1
