"""HTTP routes for Mini Content Publishing Queue."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status

from app.schemas import (
    ArticleCreate,
    ArticlePatchRequest,
    ArticleResponse,
    CommentCreate,
    CommentResponse,
    EditorResponse,
    SchemaValidationError,
    StatusChangeRequest,
    TriageResponse,
    validate_positive_id,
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
    list_editors,
    patch_article,
)
from app.triage import recommend_article

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/editors", response_model=list[EditorResponse])
def list_editors_route(request: Request) -> list[EditorResponse]:
    return list_editors(request.app.state.db_path)


def _id(value: str) -> int:
    try:
        return validate_positive_id(value)
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc


def _not_found(exc: ArticleNotFoundError) -> HTTPException:
    return HTTPException(404, exc.to_detail())


@router.post(
    "/articles",
    status_code=status.HTTP_201_CREATED,
    response_model=ArticleResponse,
)
def create_article_route(
    payload: ArticleCreate, request: Request
) -> ArticleResponse:
    return create_article(request.app.state.db_path, payload)


@router.get("/articles", response_model=list[ArticleResponse])
def list_articles_route(
    request: Request,
    status: Literal["DRAFT", "IN_REVIEW", "PUBLISHED"] | None = None,
    priority: Literal["low", "normal", "high"] | None = None,
) -> list[ArticleResponse]:
    return list_articles(
        request.app.state.db_path, status=status, priority=priority
    )


@router.get("/articles/{id}", response_model=ArticleResponse)
def get_article_route(id: str, request: Request) -> ArticleResponse:
    try:
        return get_article(request.app.state.db_path, _id(id))
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc


@router.patch("/articles/{id}", response_model=ArticleResponse)
def patch_article_route(
    id: str, payload: ArticlePatchRequest, request: Request
) -> ArticleResponse:
    try:
        return patch_article(
            request.app.state.db_path, _id(id), payload.to_patch()
        )
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc
    except ArticleConflictError as exc:
        raise HTTPException(409, exc.to_detail()) from exc


@router.patch("/articles/{id}/status", response_model=ArticleResponse)
def change_article_status_route(
    id: str, payload: StatusChangeRequest, request: Request
) -> ArticleResponse:
    try:
        return change_article_status(
            request.app.state.db_path, _id(id), payload.to_change()
        )
    except SchemaValidationError as exc:
        raise HTTPException(422, exc.to_detail()) from exc
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc
    except ArticleConflictError as exc:
        raise HTTPException(409, exc.to_detail()) from exc


@router.post(
    "/articles/{id}/comments",
    status_code=status.HTTP_201_CREATED,
    response_model=CommentResponse,
)
def create_comment_route(
    id: str, payload: CommentCreate, request: Request
) -> dict:
    try:
        return create_comment(
            request.app.state.db_path, _id(id), payload.author_id, payload.text
        )
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc


@router.get("/articles/{id}/comments", response_model=list[CommentResponse])
def list_comments_route(id: str, request: Request) -> list[dict]:
    try:
        return list_comments(request.app.state.db_path, _id(id))
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc


@router.post("/articles/{id}/triage", response_model=TriageResponse)
def triage_article_route(id: str, request: Request) -> TriageResponse:
    """Return a review-only recommendation without modifying stored data."""
    try:
        article = get_article(request.app.state.db_path, _id(id))
    except ArticleNotFoundError as exc:
        raise _not_found(exc) from exc
    return recommend_article(
        article,
        mode=request.app.state.triage_mode,
        mock_response=request.app.state.triage_mock_response,
        mock_error=request.app.state.triage_mock_error,
    )
