"""Usage tracking, estimated cost calculation, and admin dashboard queries.

Pricing comes exclusively from `MODEL_CATALOG` in `app/core/config.py`.
All costs returned by this module are explicitly labeled as estimates.
If token counts or pricing are unavailable, `None` is returned rather than
inventing a number.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import MODEL_CATALOG
from app.db.models import RequestLog
from app.schemas.admin import (
    MetricsSummaryResponse,
    ModelMetricItem,
    RequestLogItem,
    RequestLogsPageResponse,
)


def calculate_estimated_cost_usd(
    model_id: str,
    input_tokens: Optional[int],
    output_tokens: Optional[int],
) -> Optional[float]:
    """Calculate estimated USD cost from central `MODEL_CATALOG` pricing.

    Returns `None` if pricing or token counts are unavailable.
    """
    model_cfg = MODEL_CATALOG.get(model_id)
    if model_cfg is None:
        return None
    if (
        model_cfg.input_cost_per_1m_tokens is None
        or model_cfg.output_cost_per_1m_tokens is None
    ):
        return None
    if input_tokens is None or output_tokens is None:
        return None

    input_cost = (input_tokens / 1_000_000.0) * model_cfg.input_cost_per_1m_tokens
    output_cost = (output_tokens / 1_000_000.0) * model_cfg.output_cost_per_1m_tokens
    return round(input_cost + output_cost, 8)


@dataclass(frozen=True)
class RequestRecordInput:
    """Data required to persist a single request record in SQLite."""

    request_id: str
    tenant_scope: str
    requested_model: str
    selected_model: str
    provider: str
    routing_category: Optional[str]
    routing_reason: Optional[str]
    cache_hit: bool
    cache_similarity: Optional[float]
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    total_tokens: Optional[int]
    estimated_cost_usd: Optional[float]
    latency_ms: float
    success: bool
    cache_status: str = "bypassed"
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    fallback_used: bool = False
    primary_model_failed: Optional[str] = None
    primary_error: Optional[str] = None
    retry_count: int = 0
    request_label: Optional[str] = None


def record_request_log(db: Session, data: RequestRecordInput) -> RequestLog:
    """Insert a RequestLog row and commit it to SQLite."""
    row = RequestLog(
        request_id=data.request_id,
        tenant_scope=data.tenant_scope,
        requested_model=data.requested_model,
        selected_model=data.selected_model,
        provider=data.provider,
        routing_category=data.routing_category,
        routing_reason=data.routing_reason,
        cache_hit=data.cache_hit,
        cache_status=data.cache_status,
        cache_similarity=data.cache_similarity,
        input_tokens=data.input_tokens,
        output_tokens=data.output_tokens,
        total_tokens=data.total_tokens,
        estimated_cost_usd=data.estimated_cost_usd,
        latency_ms=round(data.latency_ms, 2),
        success=data.success,
        error_type=data.error_type,
        error_message=data.error_message,
        fallback_used=data.fallback_used,
        primary_model_failed=data.primary_model_failed,
        primary_error=data.primary_error,
        retry_count=data.retry_count,
        request_label=data.request_label,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_metrics_summary(db: Session) -> MetricsSummaryResponse:
    """Compute aggregate KPIs directly from stored `request_logs` rows."""
    total_requests = int(db.scalar(select(func.count(RequestLog.id))) or 0)
    if total_requests == 0:
        return MetricsSummaryResponse(
            total_requests=0,
            successful_requests=0,
            failed_requests=0,
            cache_hits=0,
            cache_misses=0,
            cache_bypassed=0,
            cache_hit_rate=0.0,
            fallback_count=0,
            average_latency_ms=None,
            total_input_tokens=None,
            total_output_tokens=None,
            total_tokens=None,
            estimated_total_cost_usd=None,
        )

    successful = int(
        db.scalar(select(func.count(RequestLog.id)).where(RequestLog.success.is_(True))) or 0
    )
    failed = total_requests - successful
    cache_hits = int(
        db.scalar(
            select(func.count(RequestLog.id)).where(RequestLog.cache_status == "hit")
        )
        or 0
    )
    cache_misses = int(
        db.scalar(
            select(func.count(RequestLog.id)).where(RequestLog.cache_status == "miss")
        )
        or 0
    )
    cache_bypassed = total_requests - cache_hits - cache_misses
    # Only requests that actually completed a cache lookup belong in the denominator.
    cache_lookups = cache_hits + cache_misses
    cache_hit_rate = round(cache_hits / cache_lookups, 4) if cache_lookups > 0 else 0.0
    fallback_count = int(
        db.scalar(select(func.count(RequestLog.id)).where(RequestLog.fallback_used.is_(True)))
        or 0
    )
    avg_latency = db.scalar(select(func.avg(RequestLog.latency_ms)))
    total_input = db.scalar(select(func.sum(RequestLog.input_tokens)))
    total_output = db.scalar(select(func.sum(RequestLog.output_tokens)))
    total_tokens = db.scalar(select(func.sum(RequestLog.total_tokens)))
    total_cost = db.scalar(select(func.sum(RequestLog.estimated_cost_usd)))

    return MetricsSummaryResponse(
        total_requests=total_requests,
        successful_requests=successful,
        failed_requests=failed,
        cache_hits=cache_hits,
        cache_misses=cache_misses,
        cache_bypassed=cache_bypassed,
        cache_hit_rate=cache_hit_rate,
        fallback_count=fallback_count,
        average_latency_ms=round(float(avg_latency), 2) if avg_latency is not None else None,
        total_input_tokens=int(total_input) if total_input is not None else None,
        total_output_tokens=int(total_output) if total_output is not None else None,
        total_tokens=int(total_tokens) if total_tokens is not None else None,
        estimated_total_cost_usd=round(float(total_cost), 8) if total_cost is not None else None,
    )


def get_model_metrics(db: Session) -> List[ModelMetricItem]:
    """Return per-model aggregated stats from `request_logs`."""
    stmt = (
        select(
            RequestLog.selected_model,
            RequestLog.provider,
            func.count(RequestLog.id).label("request_count"),
            func.avg(RequestLog.latency_ms).label("avg_latency"),
            func.sum(RequestLog.total_tokens).label("total_tokens"),
            func.sum(RequestLog.estimated_cost_usd).label("total_cost"),
        )
        .group_by(RequestLog.selected_model, RequestLog.provider)
        .order_by(func.count(RequestLog.id).desc())
    )
    rows = db.execute(stmt).all()

    items: List[ModelMetricItem] = []
    for row in rows:
        success_count = int(
            db.scalar(
                select(func.count(RequestLog.id)).where(
                    RequestLog.selected_model == row.selected_model,
                    RequestLog.provider == row.provider,
                    RequestLog.success.is_(True),
                )
            )
            or 0
        )
        cache_hits = int(
            db.scalar(
                select(func.count(RequestLog.id)).where(
                    RequestLog.selected_model == row.selected_model,
                    RequestLog.provider == row.provider,
                    RequestLog.cache_hit.is_(True),
                )
            )
            or 0
        )
        fallback_count = int(
            db.scalar(
                select(func.count(RequestLog.id)).where(
                    RequestLog.selected_model == row.selected_model,
                    RequestLog.provider == row.provider,
                    RequestLog.fallback_used.is_(True),
                )
            )
            or 0
        )
        items.append(
            ModelMetricItem(
                selected_model=row.selected_model,
                provider=row.provider,
                request_count=int(row.request_count),
                success_count=success_count,
                failure_count=int(row.request_count) - success_count,
                cache_hits=cache_hits,
                fallback_count=fallback_count,
                average_latency_ms=(
                    round(float(row.avg_latency), 2) if row.avg_latency is not None else None
                ),
                total_tokens=int(row.total_tokens) if row.total_tokens is not None else None,
                estimated_cost_usd=(
                    round(float(row.total_cost), 8) if row.total_cost is not None else None
                ),
            )
        )
    return items


def get_request_logs_page(
    db: Session,
    limit: int = 20,
    offset: int = 0,
) -> RequestLogsPageResponse:
    """Fetch a paginated page of recent request logs (newest first)."""
    total = int(db.scalar(select(func.count(RequestLog.id))) or 0)
    stmt = (
        select(RequestLog)
        .order_by(RequestLog.timestamp.desc(), RequestLog.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = db.scalars(stmt).all()
    items = [
        RequestLogItem(
            request_id=row.request_id,
            timestamp=row.timestamp,
            requested_model=row.requested_model,
            selected_model=row.selected_model,
            provider=row.provider,
            routing_category=row.routing_category,
            routing_reason=row.routing_reason,
            cache_hit=row.cache_hit,
            cache_status=row.cache_status,
            cache_similarity=row.cache_similarity,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            total_tokens=row.total_tokens,
            estimated_cost_usd=row.estimated_cost_usd,
            latency_ms=row.latency_ms,
            success=row.success,
            error_type=row.error_type,
            error_message=row.error_message,
            fallback_used=row.fallback_used,
            primary_model_failed=row.primary_model_failed,
            retry_count=row.retry_count,
            request_label=row.request_label,
        )
        for row in rows
    ]
    return RequestLogsPageResponse(items=items, total=total, limit=limit, offset=offset)
