"""LR3 extended test suite T1: accepted AI contract-gap tests and own scenarios.

Existing T0 test modules remain untouched so T0 stays frozen for mutation comparison.
Every test uses an isolated SQLite database under pytest's tmp_path.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.database import connect, initialize_database, write_transaction
from app.main import create_app

MAX_SQLITE_INT = (1 << 63) - 1
OVERFLOW_SQLITE_INT = MAX_SQLITE_INT + 1


def _assert_validation_error(response, expected_field: str) -> None:
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["field"] == expected_field
    assert isinstance(detail["reason"], str) and detail["reason"]


def _assert_utc_iso8601(timestamp: str) -> None:
    assert timestamp.endswith("Z")
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    assert parsed.tzinfo == timezone.utc


# [AI-01] Apostrophe and SQL special characters round-trip (FR-01, FR-07, M3)


@pytest.mark.parametrize(
    ("title", "draft"),
    [
        ("O'Brien", "Notes about O'Brien's draft."),
        ("O'Brien'; DROP TABLE articles; --", "Draft with 'quotes' and -- comment"),
    ],
    ids=["apostrophe", "sql-like-payload"],
)
def test_ai01_title_and_draft_with_apostrophe_roundtrip(
    client: TestClient, title: str, draft: str
) -> None:
    created = client.post("/articles", json={"title": title, "draft": draft})

    assert created.status_code == 201
    article = created.json()
    assert article["title"] == title
    assert article["draft"] == draft

    fetched = client.get(f"/articles/{article['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == title
    assert fetched.json()["draft"] == draft

    listed = client.get("/articles")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["title"] == title


# [AI-02] Valid upper boundary of signed 64-bit SQLite INTEGER returns 404 (FR-02, §5.4)


def test_ai02_max_sqlite_int_id_returns_404_on_all_item_endpoints(
    client: TestClient,
) -> None:
    expected = {"detail": {"resource": "article", "id": MAX_SQLITE_INT}}

    assert client.get(f"/articles/{MAX_SQLITE_INT}").json() == expected
    assert client.get(f"/articles/{MAX_SQLITE_INT}").status_code == 404

    patch_resp = client.patch(
        f"/articles/{MAX_SQLITE_INT}", json={"priority": "high"}
    )
    assert patch_resp.status_code == 404
    assert patch_resp.json() == expected

    status_resp = client.patch(
        f"/articles/{MAX_SQLITE_INT}/status", json={"status": "IN_REVIEW"}
    )
    assert status_resp.status_code == 404
    assert status_resp.json() == expected

    comment_post = client.post(
        f"/articles/{MAX_SQLITE_INT}/comments",
        json={"author_id": 1, "text": "Check"},
    )
    assert comment_post.status_code == 404
    assert comment_post.json() == expected

    comment_get = client.get(f"/articles/{MAX_SQLITE_INT}/comments")
    assert comment_get.status_code == 404
    assert comment_get.json() == expected


# [AI-03] SQLite INTEGER overflow rejected with 422 on PATCH and PATCH /status (FR-03, FR-04, NFR-02)


def test_ai03_patch_and_status_reject_sqlite_int_overflow(
    client: TestClient,
) -> None:
    patch_resp = client.patch(
        f"/articles/{OVERFLOW_SQLITE_INT}", json={"priority": "high"}
    )
    _assert_validation_error(patch_resp, "id")

    status_resp = client.patch(
        f"/articles/{OVERFLOW_SQLITE_INT}/status", json={"status": "IN_REVIEW"}
    )
    _assert_validation_error(status_resp, "id")


# [AI-04] Malformed JSON and non-object body on PATCH, PATCH /status, POST /comments (NFR-02, §5.4)


@pytest.mark.parametrize(
    ("method", "path_template"),
    [
        ("patch", "/articles/{id}"),
        ("patch", "/articles/{id}/status"),
        ("post", "/articles/{id}/comments"),
    ],
    ids=["patch-article", "patch-status", "post-comment"],
)
def test_ai04_malformed_and_non_object_json_return_422_request(
    client: TestClient, method: str, path_template: str
) -> None:
    article = client.post(
        "/articles", json={"title": "Stable article", "draft": "Unchanged"}
    ).json()
    path = path_template.format(id=article["id"])

    malformed = getattr(client, method)(
        path,
        content="{bad",
        headers={"Content-Type": "application/json"},
    )
    _assert_validation_error(malformed, "request")

    array_body = getattr(client, method)(path, json=["not", "an", "object"])
    _assert_validation_error(array_body, "request")

    assert client.get(f"/articles/{article['id']}").json() == article
    assert client.get(f"/articles/{article['id']}/comments").json() == []


# [AI-05] No-op PATCH /articles/{id} performs no SQLite UPDATE (FR-03, §5.2)


def test_ai05_patch_noop_does_not_write_to_database(client: TestClient) -> None:
    article = client.post(
        "/articles",
        json={
            "title": "No-op article",
            "draft": "Original draft",
            "priority": "high",
            "editor_id": 2,
        },
    ).json()

    db_path = client.app.state.db_path
    with connect(db_path) as connection:
        connection.execute(
            """
            CREATE TRIGGER prevent_patch_noop_update
            BEFORE UPDATE ON articles
            BEGIN
                SELECT RAISE(ABORT, 'unexpected UPDATE on no-op PATCH');
            END;
            """
        )

    response = client.patch(
        f"/articles/{article['id']}",
        json={
            "title": "  No-op article  ",
            "draft": "Original draft",
            "priority": "high",
            "editor_id": 2,
        },
    )

    assert response.status_code == 200
    assert response.json() == article


# [AI-06] Explicit ROLLBACK when an exception occurs inside write_transaction (FR-07, §5.3)


def test_ai06_write_transaction_rolls_back_on_error(tmp_path) -> None:
    db_path = tmp_path / "rollback.db"
    initialize_database(db_path)

    with pytest.raises(sqlite3.IntegrityError):
        with write_transaction(db_path) as connection:
            connection.execute(
                """
                INSERT INTO articles (title, draft, status, priority, editor_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("First row", "", "DRAFT", "normal", None, "2026-12-20T10:00:00Z"),
            )
            # Violate CHECK constraint on status to trigger ROLLBACK
            connection.execute(
                """
                INSERT INTO articles (title, draft, status, priority, editor_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("Bad row", "", "INVALID", "normal", None, "2026-12-20T10:00:00Z"),
            )

    with connect(db_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    assert count == 0


# [AI-07] API-driven filter after status transitions + invalid status with valid priority (FR-02, AC-02-01, NFR-02)


def test_ai07_filter_after_api_transitions_and_invalid_status_precedence(
    client: TestClient,
) -> None:
    a1 = client.post(
        "/articles", json={"title": "First high", "priority": "high"}
    ).json()
    a2 = client.post(
        "/articles", json={"title": "Second high", "priority": "high"}
    ).json()
    a3 = client.post(
        "/articles", json={"title": "Normal review", "priority": "normal"}
    ).json()

    assert (
        client.patch(
            f"/articles/{a1['id']}/status", json={"status": "IN_REVIEW"}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/articles/{a2['id']}/status", json={"status": "PUBLISHED"}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/articles/{a3['id']}/status", json={"status": "IN_REVIEW"}
        ).status_code
        == 200
    )

    filtered = client.get(
        "/articles", params={"status": "IN_REVIEW", "priority": "high"}
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()] == [a1["id"]]

    invalid = client.get(
        "/articles", params={"status": "INVALID", "priority": "high"}
    )
    _assert_validation_error(invalid, "status")


# [AI-08] Comment validation and apostrophe preservation on PUBLISHED article (FR-06, AC-06-01, AC-06-02, NFR-02)


def test_ai08_comment_validation_and_apostrophe_on_published_article(
    client: TestClient,
) -> None:
    article = client.post("/articles", json={"title": "Published item"}).json()
    assert (
        client.patch(
            f"/articles/{article['id']}/status", json={"status": "PUBLISHED"}
        ).status_code
        == 200
    )

    bad_author = client.post(
        f"/articles/{article['id']}/comments",
        json={"author_id": 99, "text": "Valid text"},
    )
    _assert_validation_error(bad_author, "author_id")

    blank_text = client.post(
        f"/articles/{article['id']}/comments",
        json={"author_id": 1, "text": "   \t\n  "},
    )
    _assert_validation_error(blank_text, "text")
    assert client.get(f"/articles/{article['id']}/comments").json() == []

    valid = client.post(
        f"/articles/{article['id']}/comments",
        json={"author_id": 2, "text": "  Check quote from O'Brien  "},
    )
    assert valid.status_code == 201
    comment = valid.json()
    assert comment["article_id"] == article["id"]
    assert comment["author_id"] == 2
    assert comment["text"] == "Check quote from O'Brien"
    _assert_utc_iso8601(comment["created_at"])

    assert client.get(f"/articles/{article['id']}/comments").json() == [comment]


# [OWN-01] M2-focused HTTP verification: priority + editor_id 999 rejected, follow-up GET unchanged (FR-03, AC-03-02, D-03)


def test_own01_mixed_patch_priority_and_editor_999_leaves_get_unchanged(
    client: TestClient,
) -> None:
    article = client.post(
        "/articles",
        json={"title": "Atomicity check", "priority": "low", "editor_id": 1},
    ).json()

    rejected = client.patch(
        f"/articles/{article['id']}",
        json={"priority": "high", "editor_id": 999},
    )
    _assert_validation_error(rejected, "editor_id")

    after_get = client.get(f"/articles/{article['id']}")
    assert after_get.status_code == 200
    assert after_get.json()["priority"] == "low"
    assert after_get.json()["editor_id"] == 1
    assert after_get.json() == article

    listed = client.get("/articles")
    assert listed.status_code == 200
    assert listed.json() == [article]


# [OWN-02] Full editorial lifecycle with apostrophe, PUBLISHED immutability, and Comment persistence after restart (FR-01..FR-07, US-07)


def test_own02_editorial_lifecycle_and_comment_survive_restart(tmp_path) -> None:
    db_file = tmp_path / "lr3_lifecycle.db"

    with TestClient(create_app(db_file)) as first_client:
        created = first_client.post(
            "/articles",
            json={
                "title": "  O'Brien's column  ",
                "draft": "Initial notes on O'Brien.",
                "priority": "normal",
                "editor_id": 1,
            },
        )
        assert created.status_code == 201
        article = created.json()
        assert article["title"] == "O'Brien's column"

        in_review = first_client.patch(
            f"/articles/{article['id']}/status", json={"status": "IN_REVIEW"}
        )
        assert in_review.status_code == 200
        assert in_review.json()["status"] == "IN_REVIEW"

        published = first_client.patch(
            f"/articles/{article['id']}/status", json={"status": "PUBLISHED"}
        )
        assert published.status_code == 200
        final_article = published.json()
        assert final_article["status"] == "PUBLISHED"

        for forbidden_status in ("DRAFT", "IN_REVIEW"):
            conflict = first_client.patch(
                f"/articles/{article['id']}/status",
                json={"status": forbidden_status},
            )
            assert conflict.status_code == 409
            assert conflict.json()["detail"]["field"] == "status"
            assert (
                first_client.get(f"/articles/{article['id']}").json()["status"]
                == "PUBLISHED"
            )

        unassign = first_client.patch(
            f"/articles/{article['id']}", json={"editor_id": None}
        )
        assert unassign.status_code == 409
        assert unassign.json()["detail"]["field"] == "status"
        assert (
            first_client.get(f"/articles/{article['id']}").json()["editor_id"]
            == 1
        )

        comment_resp = first_client.post(
            f"/articles/{article['id']}/comments",
            json={"author_id": 2, "text": "  Source for O'Brien verified.  "},
        )
        assert comment_resp.status_code == 201
        final_comment = comment_resp.json()
        assert final_comment["text"] == "Source for O'Brien verified."

    with TestClient(create_app(db_file)) as restarted_client:
        assert (
            restarted_client.get(f"/articles/{article['id']}").json()
            == final_article
        )
        assert (
            restarted_client.get(f"/articles/{article['id']}/comments").json()
            == [final_comment]
        )
