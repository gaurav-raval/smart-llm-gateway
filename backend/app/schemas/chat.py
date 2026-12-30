"""Schemas for POST /v1/chat/completions and GET /v1/models."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """A single chat turn in role/content format."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=20000)


class ChatCompletionRequest(BaseModel):
    """Request payload for the unified chat completion endpoint."""

    model: str = Field(
        default="auto",
        description='Configured model ID or "auto" to use rule-based routing.',
    )
    messages: List[ChatMessage] = Field(min_length=1, max_length=50)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=1, le=8192)
    cache_enabled: Optional[bool] = Field(
        default=None,
        description="Optional per-request override to bypass cache for testing.",
    )
    metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional request metadata (e.g., demo app name or label).",
    )


class TokenUsage(BaseModel):
    """Normalized token counts returned when provided by the upstream LLM."""

    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


class ChatCompletionResponse(BaseModel):
    """Consistent gateway response returned to every client."""

    request_id: str
    content: str
    model: str
    provider: str
    requested_model: str
    routing_category: str
    routing_reason: str
    cache_hit: bool
    cache_status: Literal["hit", "miss", "bypassed"]
    cache_similarity: Optional[float] = None
    latency_ms: float
    usage: TokenUsage
    estimated_cost_usd: Optional[float] = None
    cost_is_estimate: bool = True
    fallback_used: bool = False
    retry_count: int = 0
    primary_model_failed: Optional[str] = None
    primary_error: Optional[str] = None


class ModelInfo(BaseModel):
    """Public model description returned by GET /v1/models."""

    model_id: str
    provider: str
    display_name: str
    configured: bool
    input_cost_per_1m_tokens: Optional[float]
    output_cost_per_1m_tokens: Optional[float]
    cost_is_estimate: bool = True
    description: str


class ModelsListResponse(BaseModel):
    """Response payload for GET /v1/models."""

    models: List[ModelInfo]
    default_primary_model: str
    default_fallback_model: str
    auto_routing_enabled: bool = True
