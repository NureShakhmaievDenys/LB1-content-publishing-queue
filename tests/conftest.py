"""Fixtures that keep every test isolated from the working SQLite database."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as test_client:
        yield test_client

