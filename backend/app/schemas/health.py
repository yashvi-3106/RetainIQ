"""Health-check response schema."""

from datetime import datetime
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response model returned by the health-check endpoint."""

    status: str = Field(..., examples=["ok"])
    service: str = Field(..., examples=["RetainIQ API"])
    version: str = Field(..., examples=["0.1.0"])
    environment: str = Field(..., examples=["development"])
    database: str = Field(default="unknown", examples=["connected"])
    timestamp: datetime
