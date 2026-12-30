"""Transparent, rule-based model router.

Instead of a black-box ML classifier, this module uses simple, readable
keyword rules to map a prompt into one of three categories:
- coding
- reasoning
- general (fallback default)

This makes routing decisions predictable, testable, and easy to explain.
Note: keyword rules are a heuristic and do not perfectly understand task
complexity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from app.core.config import MODEL_CATALOG, Settings
from app.schemas.chat import ChatMessage

# Ordered routing rules live here in one place.
# Coding is checked before reasoning so prompts like "explain this Python bug"
# route to the coding model.
ROUTING_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    (
        "coding",
        (
            "```",
            "python",
            "javascript",
            "typescript",
            "sql",
            "fastapi",
            "react",
            "next.js",
            "dockerfile",
            "regex",
            "debug",
            "stack trace",
            "refactor",
            "unit test",
            "write code",
            "function",
            "algorithm",
            "api endpoint",
            "bug",
        ),
    ),
    (
        "reasoning",
        (
            "step by step",
            "analyze",
            "compare",
            "trade-off",
            "tradeoff",
            "pros and cons",
            "architecture",
            "prove",
            "derive",
            "calculate",
            "probability",
            "why does",
            "root cause",
            "design a system",
        ),
    ),
]


class UnsupportedModelError(ValueError):
    """Raised when a client requests a model outside the configured allowlist."""


@dataclass(frozen=True)
class RoutingDecision:
    """Output of the model router."""

    selected_model: str
    provider: str
    category: str
    reason: str
    fallback_model: str | None


def _latest_user_text(messages: List[ChatMessage]) -> str:
    """Return the most recent user message text, lowercased for matching."""
    for message in reversed(messages):
        if message.role == "user":
            return message.content.lower()
    return messages[-1].content.lower()


def _keyword_matches(keyword: str, text: str) -> bool:
    """Match whole words for alphanumeric keywords so 'sql' won't match 'sqlite'."""
    if keyword.replace(" ", "").replace("-", "").replace(".", "").isalnum():
        return re.search(rf"\b{re.escape(keyword)}\b", text) is not None
    return keyword in text


def classify_prompt(messages: List[ChatMessage]) -> Tuple[str, str]:
    """Classify messages into `(category, reason)` using `ROUTING_RULES`."""
    text = _latest_user_text(messages)

    for category, keywords in ROUTING_RULES:
        for keyword in keywords:
            if _keyword_matches(keyword, text):
                return (
                    category,
                    f"Matched {category} rule keyword '{keyword}'.",
                )

    return ("general", "No specialized rule matched; defaulted to general category.")


def _model_for_category(category: str, settings: Settings) -> str:
    mapping: Dict[str, str] = {
        "coding": settings.coding_model,
        "reasoning": settings.reasoning_model,
        "general": settings.general_model,
    }
    return mapping.get(category, settings.primary_model)


def _pick_fallback_model(selected_model: str, settings: Settings) -> str | None:
    """Choose a fallback model different from the selected primary model."""
    candidate = settings.fallback_model
    if candidate and candidate != selected_model and candidate in MODEL_CATALOG:
        return candidate
    return None


def route_request(
    requested_model: str,
    messages: List[ChatMessage],
    settings: Settings,
) -> RoutingDecision:
    """Select the target model for a request.

    - If `requested_model == "auto"`, apply rule-based classification.
    - Otherwise, require the requested model to be in `MODEL_CATALOG`.
    """
    normalized = requested_model.strip()

    if normalized.lower() == "auto":
        category, reason = classify_prompt(messages)
        selected = _model_for_category(category, settings)
        if selected not in MODEL_CATALOG:
            selected = settings.primary_model
            reason = f"{reason} Configured {category} model not in allowlist; used primary model."
        model_cfg = MODEL_CATALOG[selected]
        return RoutingDecision(
            selected_model=selected,
            provider=model_cfg.provider,
            category=category,
            reason=reason,
            fallback_model=_pick_fallback_model(selected, settings),
        )

    if normalized not in MODEL_CATALOG:
        allowed = ", ".join(sorted(MODEL_CATALOG.keys()))
        raise UnsupportedModelError(
            f"Model '{normalized}' is not in the configured allowlist. "
            f"Use 'auto' or one of: {allowed}."
        )

    model_cfg = MODEL_CATALOG[normalized]
    return RoutingDecision(
        selected_model=normalized,
        provider=model_cfg.provider,
        category="explicit",
        reason=f"Client explicitly requested allowlisted model '{normalized}'.",
        fallback_model=_pick_fallback_model(normalized, settings),
    )
