"""Safe application metadata. No infrastructure secrets are included."""

from fastapi import APIRouter, Depends

from app.core.branding import PRODUCT_TITLE, TAGLINE
from app.core.config import Settings, get_settings
from app.schemas.system import CapabilitiesResponse, SystemInfoResponse

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/info", response_model=SystemInfoResponse)
def system_info(settings: Settings = Depends(get_settings)) -> SystemInfoResponse:
    return SystemInfoResponse(
        name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        title=PRODUCT_TITLE,
        tagline=TAGLINE,
    )


@router.get("/capabilities", response_model=CapabilitiesResponse)
def capabilities(settings: Settings = Depends(get_settings)) -> CapabilitiesResponse:
    return CapabilitiesResponse(
        extraction_enabled=settings.extraction_enabled,
        external_document_content_allowed=settings.llm_allow_external_document_content,
        provider=settings.llm_provider if settings.extraction_enabled else "",
        model=settings.llm_model if settings.extraction_enabled else "",
        free_tier_only=settings.llm_free_tier_only,
        paid_fallback=settings.llm_allow_paid_fallback,
        embedding_model=settings.embedding_model,
        keyword_search=True,
    )
