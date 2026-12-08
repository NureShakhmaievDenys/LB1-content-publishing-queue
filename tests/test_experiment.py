"""Мікроексперимент ЛР2: тести предиката matches_priority (T16).

Структура тестів однакова з тестами matches_status (T15), щоб задачі були
порівнянні: None не фільтрує, точний збіг, інше значення, регістр, незмінність Article.
"""

from __future__ import annotations

import copy

import pytest

from app.services import matches_priority


def make_article(priority: str = "normal") -> dict:
    return {
        "id": 1,
        "title": "Новини дня",
        "draft": "",
        "status": "DRAFT",
        "priority": priority,
        "editor_id": None,
        "created_at": "2026-12-08T10:00:00Z",
    }


@pytest.mark.parametrize("priority", ["low", "normal", "high"])
def test_none_means_no_filter(priority) -> None:
    assert matches_priority(make_article(priority), None) is True


@pytest.mark.parametrize("priority", ["low", "normal", "high"])
def test_exact_value_matches(priority) -> None:
    assert matches_priority(make_article(priority), priority) is True


@pytest.mark.parametrize(
    ("priority", "value"),
    [("low", "normal"), ("normal", "high"), ("high", "low")],
)
def test_other_value_does_not_match(priority, value) -> None:
    assert matches_priority(make_article(priority), value) is False


@pytest.mark.parametrize("value", ["HIGH", "High", " high", "high ", ""])
def test_comparison_is_exact_and_case_sensitive(value) -> None:
    assert matches_priority(make_article("high"), value) is False


def test_article_is_not_modified() -> None:
    article = make_article("high")
    snapshot = copy.deepcopy(article)

    matches_priority(article, "high")
    matches_priority(article, "low")
    matches_priority(article, None)

    assert article == snapshot


def test_does_not_touch_database(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("matches_priority must not access the database")

    monkeypatch.setattr("app.services.connect", forbidden)

    assert matches_priority(make_article("low"), "low") is True
