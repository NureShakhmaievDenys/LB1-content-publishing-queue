"""HTTP routes that are available in the baseline application."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.database import connect
from app.schemas import EditorResponse

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Return a deterministic availability response."""
    return {"status": "ok"}


@router.get("/editors", response_model=list[EditorResponse])
def list_editors(request: Request) -> list[EditorResponse]:
    """Return the two fixed editors ordered by identifier."""
    with connect(request.app.state.db_path) as connection:
        rows = connection.execute(
            "SELECT id, name FROM editors ORDER BY id ASC"
        ).fetchall()
    return [EditorResponse(id=row["id"], name=row["name"]) for row in rows]

