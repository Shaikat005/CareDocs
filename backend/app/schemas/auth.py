"""Authentication requests and responses."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=200)


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str


class SessionResponse(BaseModel):
    user: UserResponse
    csrf_token: str
