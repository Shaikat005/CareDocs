"""Public response models for health and system metadata."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    name: str
    title: str
    tagline: str
    version: str
    docs: str


class LivenessResponse(BaseModel):
    status: Literal["live"]
    service: str


class DependencyCheckResponse(BaseModel):
    status: Literal["up", "down"]
    latency_ms: float = Field(ge=0)
    detail: str | None = None


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, DependencyCheckResponse]


class CapabilitiesResponse(BaseModel):
    extraction_enabled: bool
    external_document_content_allowed: bool
    provider: str
    model: str
    free_tier_only: bool
    paid_fallback: bool
    embedding_model: str
    keyword_search: bool


class SystemInfoResponse(BaseModel):
    name: str
    version: str
    environment: Literal["development", "test", "production"]
    title: str
    tagline: str


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
