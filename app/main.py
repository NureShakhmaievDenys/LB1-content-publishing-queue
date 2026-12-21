"""FastAPI application factory for Mini Content Publishing Queue."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.database import initialize_database
from app.routes import router
from app.schemas import format_validation_error

DEFAULT_DB_PATH = Path("data/app.db")


def create_app(
    db_path: str | Path = DEFAULT_DB_PATH,
    *,
    init_db: bool = True,
    triage_mode: str = "disabled",
) -> FastAPI:
    """Build an application bound to the supplied SQLite database path."""
    database_path = Path(db_path)
    if init_db:
        initialize_database(database_path)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        initialize_database(application.state.db_path)
        yield

    application = FastAPI(
        title="Mini Content Publishing Queue",
        lifespan=lifespan,
    )
    application.state.db_path = database_path
    # The lab uses only deterministic offline providers.  No network call or
    # secret is needed to obtain a recommendation.
    application.state.triage_mode = triage_mode
    application.state.triage_mock_response = None
    application.state.triage_mock_error = None

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": format_validation_error(exc)},
        )

    application.include_router(router)
    return application


app = create_app(init_db=False)
