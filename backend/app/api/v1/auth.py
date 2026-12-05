"""Login and logout."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.records import User, UserSession
from app.schemas.auth import LoginRequest, SessionResponse, UserResponse
from app.services.auth import (
    AuthService,
    clear_session_cookie,
    get_auth_service,
    get_current_session,
    get_current_user,
    require_csrf,
    set_session_cookie,
)
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=SessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionResponse:
    address = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        settings,
        f"login:{address}",
        limit=settings.login_rate_limit,
        window_seconds=settings.login_rate_window_seconds,
    )
    record = auth.authenticate(payload.email, payload.password)
    if record is None:
        raise AppError(
            "The email or password is incorrect.",
            code="invalid_credentials",
            status_code=401,
        )
    session.commit()
    set_session_cookie(response, auth.raw_token(record), settings)
    user = session.get(User, record.user_id)
    if user is None:
        raise AppError("Sign in to continue.", code="unauthorized", status_code=401)
    return SessionResponse(
        user=UserResponse(id=user.id, email=user.email), csrf_token=record.csrf_token
    )


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    record: UserSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    auth: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    auth.revoke(record)
    session.commit()
    clear_session_cookie(response, settings)
    response.status_code = 204
    return response


@router.get("/me", response_model=SessionResponse)
def me(
    record: UserSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
) -> SessionResponse:
    return SessionResponse(
        user=UserResponse(id=user.id, email=user.email), csrf_token=record.csrf_token
    )
