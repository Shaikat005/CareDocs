"""Process liveness and dependency readiness."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.schemas.system import LivenessResponse, ReadinessResponse
from app.services.health import HealthService, check_postgres, check_redis

router = APIRouter(prefix="/health", tags=["health"])


def get_health_service(settings: Settings = Depends(get_settings)) -> HealthService:
    return HealthService(settings, postgres_checker=check_postgres, redis_checker=check_redis)


@router.get("/live", response_model=LivenessResponse)
def live(settings: Settings = Depends(get_settings)) -> LivenessResponse:
    """Report that this process can serve HTTP. It does not check dependencies."""
    return LivenessResponse(status="live", service=settings.app_name)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
def ready(service: HealthService = Depends(get_health_service)) -> ReadinessResponse | JSONResponse:
    """Check PostgreSQL and Redis with a short timeout."""
    report = service.readiness()
    payload = ReadinessResponse.model_validate(report.model_dump())
    if payload.status != "ready":
        return JSONResponse(
            status_code=503,
            content=payload.model_dump(mode="json", exclude_none=True),
        )
    return payload
