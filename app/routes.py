"""HTTP routes for Mini Content Publishing Queue."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status

from app.database import connect
from app.schemas import (
    ArticleResponse,
    CommentCreate,
    CommentResponse,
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
    create_comment,
    get_article,
    list_articles,
    list_comments,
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


async def _json(request: Request) -> object:
    try:
        return await request.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(422, {"field": "request", "reason": "invalid JSON body"}) from exc


def _id(value: str) -> int:
    try:
        return validate_positive_id(value)
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc


def _not_found(exc: ArticleNotFoundError) -> HTTPException:
    return HTTPException(404, exc.to_detail())


@router.post("/articles", status_code=status.HTTP_201_CREATED, response_model=ArticleResponse)
async def create_article_route(request: Request) -> ArticleResponse:
    try:
        return create_article(request.app.state.db_path, validate_article_create(await _json(request)))
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc


@router.get("/articles", response_model=list[ArticleResponse])
def list_articles_route(
    request: Request,
    status: Literal["DRAFT", "IN_REVIEW", "PUBLISHED"] | None = None,
    priority: Literal["low", "normal", "high"] | None = None,
) -> list[ArticleResponse]:
    return list_articles(request.app.state.db_path, status=status, priority=priority)


@router.get("/articles/{id}", response_model=ArticleResponse)
def get_article_route(id: str, request: Request) -> ArticleResponse:
    try:
        return get_article(request.app.state.db_path, _id(id))
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc


@router.patch("/articles/{id}", response_model=ArticleResponse)
async def patch_article_route(id: str, request: Request) -> ArticleResponse:
    try:
        return patch_article(request.app.state.db_path, _id(id), validate_article_patch(await _json(request)))
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc
    except ArticleConflictError as exc:
        raise HTTPException(409, exc.to_detail()) from exc


@router.patch("/articles/{id}/status", response_model=ArticleResponse)
async def change_article_status_route(id: str, request: Request) -> ArticleResponse:
    try:
        return change_article_status(request.app.state.db_path, _id(id), validate_status_change(await _json(request)))
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc
    except ArticleConflictError as exc:
        raise HTTPException(409, exc.to_detail()) from exc


@router.post("/articles/{id}/comments", status_code=201, response_model=CommentResponse)
def create_comment_route(id: str, payload: CommentCreate, request: Request) -> dict:
    try:
        return create_comment(request.app.state.db_path, _id(id), payload.author_id, payload.text)
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc


@router.get("/articles/{id}/comments", response_model=list[CommentResponse])
def list_comments_route(id: str, request: Request) -> list[dict]:
    try:
        return list_comments(request.app.state.db_path, _id(id))
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc
