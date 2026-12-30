"""FastAPI application entrypoint for Smart LLM Gateway."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, chat, health, models
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import init_db
from app.services.cache_service import SemanticCacheService
from app.services.embedding_service import EmbeddingProvider, build_embedding_provider
from app.services.llm_service import LLMService
from app.services.rate_limit_service import RateLimitService

logger = logging.getLogger(__name__)


async def _connect_redis(redis_url: str) -> Optional[Any]:
    """Attempt to connect to Redis; return None if unreachable in dev mode."""
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
        await client.ping()
        logger.info("Connected to Redis successfully.")
        return client
    except Exception as exc:
        logger.warning(
            "Redis is unavailable (%s). Continuing with in-memory fallback for "
            "rate limiting and local semantic cache.",
            exc.__class__.__name__,
        )
        return None


def create_app(
    settings: Optional[Settings] = None,
    redis_client: Optional[Any] = None,
    llm_service: Optional[LLMService] = None,
    embedding_provider: Optional[EmbeddingProvider] = None,
    auto_connect_redis: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Accepting optional dependencies makes testing clean and deterministic
    without requiring Redis or paid LLM API keys.
    """
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # 1. Initialize SQLite tables.
        init_db()

        # 2. Connect to Redis (unless caller injected one or disabled it).
        active_redis = redis_client
        owns_redis = False
        if active_redis is None and auto_connect_redis:
            active_redis = await _connect_redis(active_settings.redis_url)
            owns_redis = active_redis is not None
        app.state.redis_client = active_redis

        # 3. Initialize embedding provider & services.
        active_embedder = embedding_provider or build_embedding_provider(
            provider_name=active_settings.embedding_provider,
            model_name=active_settings.embedding_model,
        )
        app.state.cache_service = SemanticCacheService(
            embedding_provider=active_embedder,
            redis_client=active_redis,
            enabled=active_settings.cache_enabled,
            ttl_seconds=active_settings.cache_ttl_seconds,
            similarity_threshold=active_settings.cache_similarity_threshold,
            max_entries=active_settings.cache_max_entries,
        )
        app.state.rate_limit_service = RateLimitService(
            requests_per_minute=active_settings.rate_limit_per_minute,
            window_seconds=60,
            redis_client=active_redis,
        )
        app.state.llm_service = llm_service or LLMService(settings=active_settings)

        logger.info(
            "%s v%s started (openai=%s, gemini=%s, cache=%s, embedder=%s).",
            active_settings.app_name,
            active_settings.app_version,
            active_settings.is_provider_configured("openai"),
            active_settings.is_provider_configured("gemini"),
            active_settings.cache_enabled,
            active_embedder.name,
        )
        try:
            yield
        finally:
            if owns_redis and active_redis is not None:
                await active_redis.aclose()

    app = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        description=(
            "Simplified portfolio MVP API gateway for multiple LLM providers with "
            "semantic caching, rule-based routing, fallback, rate limiting, and "
            "real usage/cost tracking."
        ),
        lifespan=lifespan,
    )

    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: active_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(models.router)
    app.include_router(chat.router)
    app.include_router(admin.router)

    return app


app = create_app()
