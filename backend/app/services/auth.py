"""Password hashing and revocable session cookies.

Passwords use Argon2id. The browser receives an HttpOnly session cookie and a
CSRF token. State-changing requests must send that token back in a header.
Logout revokes the server-side session, so a copied cookie stops working.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.records import User, UserSession

SESSION_COOKIE = "caredocs_session"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return bool(_hasher.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError):
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_email(email: str) -> str:
    return email.strip().lower()


class AuthService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._issued_tokens: dict[uuid.UUID, str] = {}

    def create_user(self, email: str, password: str) -> User:
        user = User(
            email=normalize_email(email),
            password_hash=hash_password(password),
        )
        self._session.add(user)
        return user

    def authenticate(self, email: str, password: str) -> UserSession | None:
        statement = select(User).where(User.email == normalize_email(email))
        user = self._session.scalars(statement).one_or_none()
        if user is None or not verify_password(user.password_hash, password):
            return None
        return self.issue_session(user)

    def issue_session(self, user: User) -> UserSession:
        token = secrets.token_urlsafe(32)
        record = UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            csrf_token=secrets.token_urlsafe(32),
            expires_at=datetime.now(UTC) + timedelta(hours=self._settings.session_ttl_hours),
        )
        self._session.add(record)
        self._session.flush()
        self._issued_tokens[record.id] = token
        return record

    def raw_token(self, record: UserSession) -> str:
        token = self._issued_tokens.get(record.id)
        if token is None:
            raise AppError(
                "The session could not be issued.",
                code="session_error",
                status_code=500,
            )
        return token

    def revoke(self, record: UserSession) -> None:
        record.revoked_at = datetime.now(UTC)

    def session_from_token(self, token: str | None) -> UserSession | None:
        if not token:
            return None
        statement = select(UserSession).where(UserSession.token_hash == hash_token(token))
        record = self._session.scalars(statement).one_or_none()
        if record is None or record.revoked_at is not None:
            return None
        expires_at = record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            return None
        return record


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", secure=settings.session_cookie_secure, samesite="lax"
    )


def get_auth_service(
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    return AuthService(session, settings)


def get_current_session(
    request: Request,
    auth: AuthService = Depends(get_auth_service),
) -> UserSession:
    record = auth.session_from_token(request.cookies.get(SESSION_COOKIE))
    if record is None:
        raise AppError("Sign in to continue.", code="unauthorized", status_code=401)
    return record


def get_current_user(
    record: UserSession = Depends(get_current_session),
    session: Session = Depends(get_db),
) -> User:
    user = session.get(User, record.user_id)
    if user is None:
        raise AppError("Sign in to continue.", code="unauthorized", status_code=401)
    return user


def require_csrf(
    request: Request,
    record: UserSession = Depends(get_current_session),
) -> None:
    supplied = request.headers.get("x-csrf-token", "")
    if not supplied or not hmac.compare_digest(supplied, record.csrf_token):
        raise AppError("The security token is missing or invalid.", code="csrf", status_code=403)
