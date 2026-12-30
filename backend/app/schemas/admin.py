"""Schemas for protected /admin/* dashboard endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class MetricsSummaryResponse(BaseModel):
    """Aggregate KPI metrics displayed on the Admin Overview page."""

    total_requests: int
    successful_requests: int
    failed_requests: int
    cache_hits: int
    cache_misses: int
    cache_bypassed: int
    cache_hit_rate: float
    fallback_count: int
    average_latency_ms: Optional[float]
    total_input_tokens: Optional[int]
    total_output_tokens: Optional[int]
    total_tokens: Optional[int]
    estimated_total_cost_usd: Optional[float]
    cost_is_estimate: bool = True


class ModelMetricItem(BaseModel):
    """Per-model request, latency, token, and estimated cost breakdown."""

    selected_model: str
    provider: str
    request_count: int
    success_count: int
    failure_count: int
    cache_hits: int
    fallback_count: int
    average_latency_ms: Optional[float]
    total_tokens: Optional[int]
    estimated_cost_usd: Optional[float]


class ModelMetricsResponse(BaseModel):
    """Response payload for GET /admin/metrics/models."""

    models: List[ModelMetricItem]


class RequestLogItem(BaseModel):
    """Single request history record shown in the dashboard table."""

    request_id: str
    timestamp: datetime
    requested_model: str
    selected_model: str
    provider: str
    routing_category: Optional[str]
    routing_reason: Optional[str]
    cache_hit: bool
    cache_status: str
    cache_similarity: Optional[float]
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    total_tokens: Optional[int]
    estimated_cost_usd: Optional[float]
    latency_ms: float
    success: bool
    error_type: Optional[str]
    error_message: Optional[str]
    fallback_used: bool
    primary_model_failed: Optional[str]
    retry_count: int
    request_label: Optional[str]


class RequestLogsPageResponse(BaseModel):
    """Paginated response payload for GET /admin/requests."""

    items: List[RequestLogItem]
    total: int
    limit: int
    offset: int


class CacheStatsResponse(BaseModel):
    """Live cache statistics and configuration."""

    enabled: bool
    backend: str
    embedding_provider: str
    embedding_model: str
    similarity_threshold: float
    ttl_seconds: int
    entry_count: int
    hits: int
    misses: int
    bypassed: int
    hit_rate: float
    note: str


class ProviderStatusItem(BaseModel):
    """Configuration status for a provider (never exposes API keys)."""

    provider: str
    api_key_env: str
    configured: bool
    models: List[str]
    is_primary_provider: bool
    is_fallback_provider: bool


class ProvidersStatusResponse(BaseModel):
    """Response payload for GET /admin/providers."""

    providers: List[ProviderStatusItem]
    limited_mode: bool
