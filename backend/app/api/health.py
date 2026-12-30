"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(settings: Settings = Depends(get_settings)) -> dict:
    """Liveness probe confirming the FastAPI process is running."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@router.get("/ready")
async def readiness_check(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Readiness probe reporting DB, Redis, and provider configuration status.

    Notice that no API keys or internal URLs are returned.
    """
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok = False
    redis_client = getattr(request.app.state, "redis_client", None)
    if redis_client is not None:
        try:
            await redis_client.ping()
            redis_ok = True
        except Exception:
            redis_ok = False

    openai_configured = settings.is_provider_configured("openai")
    gemini_configured = settings.is_provider_configured("gemini")
    any_provider_configured = openai_configured or gemini_configured

    status_value = "ready" if db_ok else "degraded"
    return {
        "status": status_value,
        "database": "ok" if db_ok else "error",
        "redis": "ok" if redis_ok else "unavailable (using in-memory fallback)",
        "providers": {
            "openai": openai_configured,
            "gemini": gemini_configured,
        },
        "limited_mode": not (openai_configured and gemini_configured),
        "inference_ready": any_provider_configured,
    }
