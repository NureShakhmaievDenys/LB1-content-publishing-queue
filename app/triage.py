"""Deterministic offline triage for LR4 recommendations.

The module deliberately has no network client.  ``mock`` emulates a provider
response for tests while ``disabled`` always follows the local rule fallback.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.schemas import ArticleResponse, TriageResponse, TriageSuggestion

_DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "category_cards.json"
_MAX_RAW_RESPONSE_BYTES = 4096


def _cards() -> list[dict[str, Any]]:
    return json.loads(_DATA_FILE.read_text(encoding="utf-8"))


def select_cards(text: str) -> list[dict[str, Any]]:
    """Select at most two positive-score cards; C-OTHER is deterministic fallback."""
    normalized = text.lower()
    cards = _cards()
    if "просимо додати" in normalized or "технічна причина невідома" in normalized:
        return [next(card for card in cards if card["id"] == "C-OTHER")]
    scored = [
        (sum(word in normalized for word in card["keywords"]), index, card)
        for index, card in enumerate(cards)
    ]
    chosen = [card for score, _, card in scored if score > 0]
    chosen.sort(key=lambda card: next(
        (-score, index)
        for score, index, item in scored
        if item["id"] == card["id"]
    ))
    if not chosen:
        return [next(card for card in cards if card["id"] == "C-OTHER")]
    return chosen[:2]


def _rule_suggestion(title: str, draft: str, cards: list[dict[str, Any]]) -> TriageSuggestion:
    text = f"{title} {draft}".lower()
    category = cards[0]["category"]
    high_terms = ("всіх", "усі", "неможливо", "втрат", "500", "недоступ", "порушення")
    medium_terms = (
        "один", "іноді", "телефон", "обхід", "tab", "простроч", "падає", "вручну"
    )
    if "але" in text and "працює" in text:
        priority = "medium"
    elif any(term in text for term in high_terms):
        priority = "high"
    elif any(term in text for term in medium_terms):
        priority = "medium"
    else:
        priority = "low"
    summary = draft.strip() or title.strip()
    if len(summary) > 160:
        summary = summary[:157].rstrip() + "..."
    return TriageSuggestion(category=category, priority=priority, summary=summary)


def _parse_provider(raw: str) -> TriageSuggestion:
    if len(raw.encode("utf-8")) > _MAX_RAW_RESPONSE_BYTES:
        raise ValueError("provider response is too large")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("provider returned invalid JSON") from exc
    try:
        return TriageSuggestion.model_validate(value, strict=True)
    except ValidationError as exc:
        raise ValueError("provider response violates schema") from exc


def recommend_article(
    article: ArticleResponse,
    *,
    mode: str,
    mock_response: str | None,
    mock_error: str | None,
) -> TriageResponse:
    """Build an auditable recommendation without writing to SQLite."""
    started = time.perf_counter()
    text = f"{article.title}\n{article.draft}"
    cards = select_cards(text)
    card_ids = [card["id"] for card in cards]
    fallback = _rule_suggestion(article.title, article.draft, cards)

    source = "rule_based"
    fallback_used = True
    error_code: str | None = "disabled"
    provider_calls = 0
    suggestion = fallback
    if mode == "mock":
        provider_calls = 1
        if mock_error in {"timeout", "unavailable"}:
            error_code = mock_error
        else:
            raw = mock_response or fallback.model_dump_json()
            try:
                suggestion = _parse_provider(raw)
                source, fallback_used, error_code = "mock", False, None
            except ValueError:
                error_code = "invalid_output"

    return TriageResponse(
        article_id=article.id,
        suggestion=suggestion,
        source=source,
        fallback_used=fallback_used,
        error_code=error_code,
        selected_card_ids=card_ids,
        retrieved_card_ids=card_ids,
        provider_calls=provider_calls,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
