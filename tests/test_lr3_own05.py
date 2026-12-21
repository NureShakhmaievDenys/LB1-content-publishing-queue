"""OWN-05: apostrophe values on the PATCH write path (FR-03, AC-03-01, NFR-02).

Written by participant 5 after T1 was frozen (a86ed85); reported separately from the
T0/T1 mutation matrix. T1 covers apostrophes on create (AI-01) and in the lifecycle
(OWN-02); this case covers the dynamic UPDATE in update_article_fields that Bandit
reports as B608, and checks that the stored values match byte for byte.
"""

from fastapi.testclient import TestClient

APOSTROPHE_TITLE = "O'Brien's column"
SQL_LIKE_DRAFT = "Quote: 'x' = 'x'; DELETE FROM articles; --"


def test_own05_patch_title_and_draft_with_apostrophes_roundtrip(
    client: TestClient,
) -> None:
    control = client.post("/articles", json={"title": "Save button"})
    target = client.post("/articles", json={"title": "Plain title", "draft": "v1"})
    assert control.status_code == 201
    assert target.status_code == 201
    article_id = target.json()["id"]

    patched = client.patch(
        f"/articles/{article_id}",
        json={"title": APOSTROPHE_TITLE, "draft": SQL_LIKE_DRAFT},
    )

    assert patched.status_code == 200
    assert patched.json()["title"] == APOSTROPHE_TITLE
    assert patched.json()["draft"] == SQL_LIKE_DRAFT

    fetched = client.get(f"/articles/{article_id}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == APOSTROPHE_TITLE
    assert fetched.json()["draft"] == SQL_LIKE_DRAFT
    assert fetched.json()["priority"] == "normal"
    assert fetched.json()["status"] == "DRAFT"

    listed = client.get("/articles")
    assert listed.status_code == 200
    assert [article["title"] for article in listed.json()] == [
        "Save button",
        APOSTROPHE_TITLE,
    ]
