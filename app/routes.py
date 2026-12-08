"""HTTP routes for Mini Content Publishing Queue."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.database import connect
from app.schemas import (
    ArticleResponse,
    EditorResponse,
    SchemaValidationError,
    validate_article_create,
    validate_positive_id,
)
from app.services import (
    ArticleNotFoundError,
    create_article,
    get_article,
    list_articles,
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


@router.post(
    "/articles",
    status_code=status.HTTP_201_CREATED,
    response_model=ArticleResponse,
)
async def create_article_route(request: Request) -> ArticleResponse:
    """Validate payload and create a new article card."""
    try:
        raw_payload = await request.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"field": "request", "reason": "invalid JSON body"},
        ) from exc

    try:
        article_in = validate_article_create(raw_payload)
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=exc.to_detail(),
        ) from exc

    return create_article(request.app.state.db_path, article_in)


@router.get("/articles", response_model=list[ArticleResponse])
def list_articles_route(request: Request) -> list[ArticleResponse]:
    """Return all articles ordered by ascending id."""
    return list_articles(request.app.state.db_path)


@router.get("/articles/{id}", response_model=ArticleResponse)
def get_article_route(id: str, request: Request) -> ArticleResponse:
    """Return a single article by positive integer id."""
    try:
        article_id = validate_positive_id(id, field="id")
    except SchemaValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=exc.to_detail(),
        ) from exc

    try:
        return get_article(request.app.state.db_path, article_id)
    except ArticleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=exc.to_detail(),
        ) from exc
