"""SQLAlchemy ORM model for durable request history."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class RequestLog(Base):
    """One row per gateway chat completion request (including cache hits and errors)."""

    __tablename__ = "request_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )
    tenant_scope: Mapped[str] = mapped_column(String(32), default="default", nullable=False)
    requested_model: Mapped[str] = mapped_column(String(128), nullable=False)
    selected_model: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    routing_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    routing_reason: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # One of: "hit", "miss", or "bypassed" (disabled, ineligible, or lookup not completed).
    cache_status: Mapped[str] = mapped_column(String(16), default="bypassed", nullable=False)
    cache_similarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    error_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    primary_model_failed: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    primary_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    request_label: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
