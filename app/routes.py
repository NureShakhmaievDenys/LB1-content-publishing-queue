"""HTTP routes for Mini Content Publishing Queue."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.database import connect
from app.schemas import (
    ArticleResponse,
    EditorResponse,
    SchemaValidationError,
    validate_article_patch,
    validate_positive_id,
    validate_status_change,
)
from app.services import (
    ArticleConflictError,
    ArticleNotFoundError,
    change_article_status,
    patch_article,
)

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


@router.patch("/articles/{id}", response_model=ArticleResponse)
async def patch_article_route(id: str, request: Request) -> ArticleResponse:
    """Partially update allowed fields of a non-published article."""
    try:
        article_id = validate_positive_id(id, field="id")
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.to_detail(),
        ) from exc

    try:
        raw_payload = await request.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"field": "request", "reason": "invalid JSON body"},
        ) from exc

    try:
        patch_data = validate_article_patch(raw_payload)
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.to_detail(),
        ) from exc

    try:
        return patch_article(request.app.state.db_path, article_id, patch_data)
    except ArticleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=exc.to_detail(),
        ) from exc
    except ArticleConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.to_detail(),
        ) from exc
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.to_detail(),
        ) from exc


@router.patch("/articles/{id}/status", response_model=ArticleResponse)
async def change_article_status_route(id: str, request: Request) -> ArticleResponse:
    """Change article status strictly according to the 3x3 transition matrix."""
    try:
        article_id = validate_positive_id(id, field="id")
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.to_detail(),
        ) from exc

    try:
        raw_payload = await request.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"field": "request", "reason": "invalid JSON body"},
        ) from exc

    try:
        status_data = validate_status_change(raw_payload)
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.to_detail(),
        ) from exc

    try:
        return change_article_status(request.app.state.db_path, article_id, status_data)
    except ArticleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=exc.to_detail(),
        ) from exc
    except ArticleConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.to_detail(),
        ) from exc


