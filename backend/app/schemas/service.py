"""Service catalog schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ServiceCreate(BaseModel):
    """Payload to register a monitored service."""

    name: str = Field(min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
    environment: Literal["production", "staging", "development", "simulator"] = "production"
    owner_team: str = Field(default="platform", min_length=2, max_length=100)
    tier: Literal["tier-1", "tier-2", "tier-3"] = "tier-1"
    description: str = Field(default="", max_length=500)


class ServiceResponse(BaseModel):
    """Service catalog response."""

    id: str
    name: str
    environment: str
    owner_team: str
    tier: str
    health_status: str
    description: str
    created_at: datetime
    updated_at: datetime
