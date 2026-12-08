"""FastAPI application factory for Mini Content Publishing Queue."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from app.database import initialize_database
from app.routes import router

DEFAULT_DB_PATH = Path("data/app.db")


def create_app(db_path: str | Path = DEFAULT_DB_PATH) -> FastAPI:
    """Build an application bound to the supplied SQLite database path."""
    database_path = Path(db_path)
    initialize_database(database_path)

    app = FastAPI(title="Mini Content Publishing Queue")
    app.state.db_path = database_path
    app.include_router(router)
    return app


app = create_app()

