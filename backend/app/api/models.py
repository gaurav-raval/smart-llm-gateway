"""Public model listing endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.chat import ModelInfo, ModelsListResponse

router = APIRouter(prefix="/v1", tags=["models"])


@router.get("/models", response_model=ModelsListResponse)
async def list_models(settings: Settings = Depends(get_settings)) -> ModelsListResponse:
    """Return the configured model allowlist and estimated pricing."""
    models = [
        ModelInfo(
            model_id=cfg.model_id,
            provider=cfg.provider,
            display_name=cfg.display_name,
            configured=settings.is_provider_configured(cfg.provider),
            input_cost_per_1m_tokens=cfg.input_cost_per_1m_tokens,
            output_cost_per_1m_tokens=cfg.output_cost_per_1m_tokens,
            cost_is_estimate=True,
            description=cfg.description,
        )
        for cfg in settings.allowed_models()
    ]
    return ModelsListResponse(
        models=models,
        default_primary_model=settings.primary_model,
        default_fallback_model=settings.fallback_model,
        auto_routing_enabled=True,
    )
