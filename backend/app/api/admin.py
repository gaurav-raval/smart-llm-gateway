"""Protected admin endpoints powering the Next.js dashboard."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.config import MODEL_CATALOG, Settings, get_settings
from app.core.security import require_admin_api_key
from app.db.session import get_db
from app.schemas.admin import (
    CacheStatsResponse,
    MetricsSummaryResponse,
    ModelMetricsResponse,
    ProviderStatusItem,
    ProvidersStatusResponse,
    RequestLogsPageResponse,
)
from app.services.cache_service import SemanticCacheService
from app.services.usage_service import (
    get_metrics_summary,
    get_model_metrics,
    get_request_logs_page,
)

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_api_key)],
)


@router.get("/metrics/summary", response_model=MetricsSummaryResponse)
async def metrics_summary(db: Session = Depends(get_db)) -> MetricsSummaryResponse:
    """Return aggregate request, latency, cache, token, and estimated cost KPIs."""
    return get_metrics_summary(db)


@router.get("/metrics/models", response_model=ModelMetricsResponse)
async def metrics_by_model(db: Session = Depends(get_db)) -> ModelMetricsResponse:
    """Return request volume, latency, tokens, and estimated cost grouped by model."""
    return ModelMetricsResponse(models=get_model_metrics(db))


@router.get("/requests", response_model=RequestLogsPageResponse)
async def list_requests(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> RequestLogsPageResponse:
    """Return paginated recent request logs from SQLite (newest first)."""
    return get_request_logs_page(db=db, limit=limit, offset=offset)


@router.get("/cache/stats", response_model=CacheStatsResponse)
async def cache_stats(request: Request) -> CacheStatsResponse:
    """Return live semantic cache statistics and active configuration."""
    cache_service: SemanticCacheService = request.app.state.cache_service
    stats = await cache_service.get_stats()
    return CacheStatsResponse(**stats)


@router.get("/providers", response_model=ProvidersStatusResponse)
async def provider_status(
    settings: Settings = Depends(get_settings),
) -> ProvidersStatusResponse:
    """Return whether each provider has credentials configured (never returns keys)."""
    grouped: Dict[str, List[str]] = defaultdict(list)
    env_names: Dict[str, str] = {}
    for cfg in MODEL_CATALOG.values():
        grouped[cfg.provider].append(cfg.model_id)
        env_names[cfg.provider] = cfg.api_key_env

    primary_provider = (
        MODEL_CATALOG[settings.primary_model].provider
        if settings.primary_model in MODEL_CATALOG
        else ""
    )
    fallback_provider = (
        MODEL_CATALOG[settings.fallback_model].provider
        if settings.fallback_model in MODEL_CATALOG
        else ""
    )

    items = [
        ProviderStatusItem(
            provider=provider,
            api_key_env=env_names[provider],
            configured=settings.is_provider_configured(provider),
            models=models,
            is_primary_provider=provider == primary_provider,
            is_fallback_provider=provider == fallback_provider,
        )
        for provider, models in sorted(grouped.items())
    ]
    configured_count = sum(1 for item in items if item.configured)
    return ProvidersStatusResponse(
        providers=items,
        limited_mode=configured_count < len(items),
    )
