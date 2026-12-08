"""HTTP routes that are available in the baseline application."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app import services
from app.database import connect
from app.schemas import CommentCreate, CommentResponse, EditorResponse
from app.services import ArticleNotFoundError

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



# --- Зріз C: коментарі ---

ArticleId = Annotated[int, Path(gt=0)]


def _article_not_found(error: ArticleNotFoundError) -> HTTPException:
    return HTTPException(
        status_code=404,
        detail={"resource": "article", "id": error.article_id},
    )


@router.post(
    "/articles/{article_id}/comments",
    status_code=201,
    response_model=CommentResponse,
)
def create_comment(
    article_id: ArticleId, payload: CommentCreate, request: Request
) -> dict:
    """Додає коментар до наявного Article, зокрема PUBLISHED."""
    try:
        return services.create_comment(
            request.app.state.db_path, article_id, payload.author_id, payload.text
        )
    except ArticleNotFoundError as error:
        raise _article_not_found(error) from error


@router.get(
    "/articles/{article_id}/comments",
    response_model=list[CommentResponse],
)
def list_comments(article_id: ArticleId, request: Request) -> list[dict]:
    """Повертає коментарі Article у порядку створення."""
    try:
        return services.list_comments(request.app.state.db_path, article_id)
    except ArticleNotFoundError as error:
        raise _article_not_found(error) from error
