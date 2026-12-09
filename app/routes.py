"""HTTP routes for Mini Content Publishing Queue."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.database import connect
from app.schemas import (
    ArticleResponse,
    EditorResponse,
    SchemaValidationError,
    validate_article_create,
    validate_article_patch,
    validate_positive_id,
    validate_status_change,
)
from app.services import (
    ArticleConflictError,
    ArticleNotFoundError,
    change_article_status,
    create_article,
    get_article,
    list_articles,
    patch_article,
)

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/editors", response_model=list[EditorResponse])
def list_editors(request: Request) -> list[EditorResponse]:
    with connect(request.app.state.db_path) as connection:
        rows = connection.execute("SELECT id, name FROM editors ORDER BY id ASC").fetchall()
    return [EditorResponse(id=row["id"], name=row["name"]) for row in rows]


async def _json_body(request: Request) -> object:
    try:
        return await request.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"field": "request", "reason": "invalid JSON body"},
        ) from exc


def _article_id_or_422(raw_id: str) -> int:
    try:
        return validate_positive_id(raw_id, field="id")
    except SchemaValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.to_detail()) from exc


@router.post("/articles", status_code=status.HTTP_201_CREATED, response_model=ArticleResponse)
async def create_article_route(request: Request) -> ArticleResponse:
    try:
        article_in = validate_article_create(await _json_body(request))
    except SchemaValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.to_detail()) from exc
    return create_article(request.app.state.db_path, article_in)


@router.get("/articles", response_model=list[ArticleResponse])
def list_articles_route(request: Request) -> list[ArticleResponse]:
    return list_articles(request.app.state.db_path)


@router.get("/articles/{id}", response_model=ArticleResponse)
def get_article_route(id: str, request: Request) -> ArticleResponse:
    try:
        return get_article(request.app.state.db_path, _article_id_or_422(id))
    except ArticleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=exc.to_detail()) from exc


@router.patch("/articles/{id}", response_model=ArticleResponse)
async def patch_article_route(id: str, request: Request) -> ArticleResponse:
    try:
        patch_data = validate_article_patch(await _json_body(request))
        return patch_article(request.app.state.db_path, _article_id_or_422(id), patch_data)
    except SchemaValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.to_detail()) from exc
    except ArticleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=exc.to_detail()) from exc
    except ArticleConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.to_detail()) from exc


@router.patch("/articles/{id}/status", response_model=ArticleResponse)
async def change_article_status_route(id: str, request: Request) -> ArticleResponse:
    try:
        status_data = validate_status_change(await _json_body(request))
        return change_article_status(
            request.app.state.db_path, _article_id_or_422(id), status_data
        )
    except SchemaValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.to_detail()) from exc
    except ArticleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=exc.to_detail()) from exc
    except ArticleConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.to_detail()) from exc
