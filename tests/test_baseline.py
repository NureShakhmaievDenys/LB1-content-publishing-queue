"""Tests for the minimal runnable baseline and import-time isolation."""

import importlib
import sys

from app.database import connect, initialize_database


def test_health_returns_ok(client) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_editor_directory_is_seeded(client) -> None:
    response = client.get("/editors")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "Editor A"},
        {"id": 2, "name": "Editor B"},
    ]


def test_initialization_is_idempotent(tmp_path) -> None:
    database_path = tmp_path / "persistent.db"
    initialize_database(database_path)
    initialize_database(database_path)

    with connect(database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM editors").fetchone()[0]

    assert count == 2


def test_importing_app_main_does_not_create_working_db(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    previous = sys.modules.pop("app.main", None)
    try:
        module = importlib.import_module("app.main")
        assert module.app is not None
        assert not (tmp_path / "data" / "app.db").exists()
    finally:
        if previous is not None:
            sys.modules["app.main"] = previous
