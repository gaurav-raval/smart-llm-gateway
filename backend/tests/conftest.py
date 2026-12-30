"""Shared pytest fixtures for Smart LLM Gateway tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.db.session import configure_database


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "test_gateway.db"
    return Settings(
        GATEWAY_API_KEY="test-gateway-key",
        ADMIN_API_KEY="test-admin-key",
        OPENAI_API_KEY="sk-test-openai-fake",
        GEMINI_API_KEY="test-gemini-fake",
        PRIMARY_MODEL="gpt-4o-mini",
        FALLBACK_MODEL="gemini/gemini-2.0-flash",
        CODING_MODEL="gpt-4o-mini",
        REASONING_MODEL="gpt-4o",
        GENERAL_MODEL="gpt-4o-mini",
        DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
        CACHE_ENABLED=True,
        CACHE_TTL_SECONDS=60,
        CACHE_SIMILARITY_THRESHOLD=0.80,
        EMBEDDING_PROVIDER="hash",
        RATE_LIMIT_PER_MINUTE=5,
        REQUEST_TIMEOUT_SECONDS=5.0,
        MAX_RETRIES=2,
        RETRY_BASE_DELAY_SECONDS=0.0,
        RETRY_MAX_DELAY_SECONDS=0.0,
    )


@pytest.fixture()
def test_db(test_settings: Settings):
    engine = configure_database(test_settings.database_url)
    yield engine
    engine.dispose()
