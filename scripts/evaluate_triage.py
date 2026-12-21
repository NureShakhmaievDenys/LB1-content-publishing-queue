"""Evaluate the deterministic LR4 fallback on a JSONL benchmark."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.schemas import ArticleResponse  # noqa: E402
from app.triage import recommend_article  # noqa: E402


def evaluate(path: Path) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        article = ArticleResponse(
            id=1,
            title=item["title"],
            draft=item["description"],
            status="DRAFT",
            priority="normal",
            editor_id=None,
            created_at="2026-01-01T00:00:00Z",
        )
        result = recommend_article(
            article, mode="disabled", mock_response=None, mock_error=None
        )
        row = {
            "id": item["id"],
            "expected_category": item["expected_category"],
            "actual_category": result.suggestion.category,
            "expected_priority": item["expected_priority"],
            "actual_priority": result.suggestion.priority,
            "selected_card_ids": result.selected_card_ids,
            "retrieved_card_ids": result.retrieved_card_ids,
            "source": result.source,
            "fallback_used": result.fallback_used,
            "error_code": result.error_code,
            "provider_calls": result.provider_calls,
            "latency_ms": result.latency_ms,
        }
        rows.append(row)
    count = len(rows)
    category = sum(row["expected_category"] == row["actual_category"] for row in rows)
    priority = sum(row["expected_priority"] == row["actual_priority"] for row in rows)
    both = sum(
        row["expected_category"] == row["actual_category"]
        and row["expected_priority"] == row["actual_priority"]
        for row in rows
    )
    return {
        "records": rows,
        "metrics": {
            "count": count,
            "category_accuracy": category / count,
            "priority_accuracy": priority / count,
            "both_accuracy": both / count,
        },
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(ROOT / "data" / "triage-test.jsonl"), ensure_ascii=False, indent=2))
