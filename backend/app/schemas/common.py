"""Shared pagination and health schemas."""

from pydantic import BaseModel


class PaginatedResponse[T](BaseModel):
    """Standard paginated list response."""

    items: list[T]
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    """Service health check payload."""

    status: str
    app: str
    environment: str
    database: str
