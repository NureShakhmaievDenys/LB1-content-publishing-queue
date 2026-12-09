"""Tests for Slice B: article PATCH, editor assignment, atomicity, and status transitions."""

from __future__ import annotations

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
