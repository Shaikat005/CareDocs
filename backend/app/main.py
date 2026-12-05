"""CareDocs FastAPI application."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import install_exception_handlers
from app.api.v1.router import router as v1_router
from app.core.branding import API_V1_PREFIX, PRODUCT_NAME, PRODUCT_TITLE, TAGLINE
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import reset_engine
from app.schemas.system import RootResponse


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    yield
    reset_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title=PRODUCT_NAME,
        summary=TAGLINE,
        description=(
            f"{PRODUCT_TITLE}. CareDocs is an independent technical interview project "
            "and is not an official Care Guide product."
        ),
        version=settings.app_version,
        lifespan=lifespan,
    )
    install_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    root = APIRouter()

    @root.get("/", response_model=RootResponse, tags=["system"])
    def root_status() -> RootResponse:
        return RootResponse(
            name=PRODUCT_NAME,
            title=PRODUCT_TITLE,
            tagline=TAGLINE,
            version=settings.app_version,
            docs="/docs",
        )

    app.include_router(root)
    app.include_router(v1_router, prefix=API_V1_PREFIX)
    return app


app = create_app()
