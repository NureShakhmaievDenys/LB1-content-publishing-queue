"""Мікроексперимент ЛР2: тести предикатів matches_status (T15) і matches_priority (T16).

Структура тестів однакова для обох функцій, щоб задачі були порівнянні:
None не фільтрує, точний збіг, інше значення, регістр, незмінність Article
та відсутність звернень до БД.
"""

from __future__ import annotations

import copy

import pytest

from app.services import matches_priority, matches_status


def make_article(status: str = "DRAFT", priority: str = "normal") -> dict:
    return {
        "id": 1,
        "title": "Новини дня",
        "draft": "",
        "status": status,
        "priority": priority,
        "editor_id": None,
        "created_at": "2026-12-08T10:00:00Z",
    }


# T15 — matches_status


@pytest.mark.parametrize("status", ["DRAFT", "IN_REVIEW", "PUBLISHED"])
def test_status_none_means_no_filter(status) -> None:
    assert matches_status(make_article(status=status), None) is True


@pytest.mark.parametrize("status", ["DRAFT", "IN_REVIEW", "PUBLISHED"])
def test_status_exact_value_matches(status) -> None:
    assert matches_status(make_article(status=status), status) is True


@pytest.mark.parametrize(
    ("status", "value"),
    [("DRAFT", "IN_REVIEW"), ("IN_REVIEW", "PUBLISHED"), ("PUBLISHED", "DRAFT")],
)
def test_status_other_value_does_not_match(status, value) -> None:
    assert matches_status(make_article(status=status), value) is False


@pytest.mark.parametrize("value", ["draft", "Draft", " DRAFT", "DRAFT ", ""])
def test_status_comparison_is_exact_and_case_sensitive(value) -> None:
    assert matches_status(make_article(status="DRAFT"), value) is False


def test_status_article_is_not_modified() -> None:
    article = make_article(status="IN_REVIEW")
    snapshot = copy.deepcopy(article)

    matches_status(article, "IN_REVIEW")
    matches_status(article, "DRAFT")
    matches_status(article, None)

    assert article == snapshot


def test_status_does_not_touch_database(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("matches_status must not access the database")

    monkeypatch.setattr("app.database.connect", forbidden)
    monkeypatch.setattr("sqlite3.connect", forbidden)

    assert matches_status(make_article(status="DRAFT"), "DRAFT") is True


# T16 — matches_priority


@pytest.mark.parametrize("priority", ["low", "normal", "high"])
def test_none_means_no_filter(priority) -> None:
    assert matches_priority(make_article(priority=priority), None) is True


@pytest.mark.parametrize("priority", ["low", "normal", "high"])
def test_exact_value_matches(priority) -> None:
    assert matches_priority(make_article(priority=priority), priority) is True


@pytest.mark.parametrize(
    ("priority", "value"),
    [("low", "normal"), ("normal", "high"), ("high", "low")],
)
def test_other_value_does_not_match(priority, value) -> None:
    assert matches_priority(make_article(priority=priority), value) is False


@pytest.mark.parametrize("value", ["HIGH", "High", " high", "high ", ""])
def test_comparison_is_exact_and_case_sensitive(value) -> None:
    assert matches_priority(make_article(priority="high"), value) is False


def test_article_is_not_modified() -> None:
    article = make_article(priority="high")
    snapshot = copy.deepcopy(article)

    matches_priority(article, "high")
    matches_priority(article, "low")
    matches_priority(article, None)

    assert article == snapshot


def test_does_not_touch_database(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("matches_priority must not access the database")

    monkeypatch.setattr("app.database.connect", forbidden)
    monkeypatch.setattr("sqlite3.connect", forbidden)

    assert matches_priority(make_article(priority="low"), "low") is True
