"""Pydantic response schemas shared by the initial routes."""

from pydantic import BaseModel, ConfigDict


class EditorResponse(BaseModel):
    """A record from the fixed editor directory."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str

