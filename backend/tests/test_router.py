"""Unit tests for rule-based model routing and allowlist enforcement."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.schemas.chat import ChatMessage
from app.services.router_service import UnsupportedModelError, route_request


def test_auto_routes_coding_prompt(test_settings: Settings) -> None:
    messages = [ChatMessage(role="user", content="Help me debug this Python function.")]
    decision = route_request("auto", messages, test_settings)

    assert decision.category == "coding"
    assert decision.selected_model == "gpt-4o-mini"
    assert decision.provider == "openai"
    assert decision.fallback_model == "gemini/gemini-2.0-flash"
    assert "coding" in decision.reason.lower()


def test_auto_routes_reasoning_prompt(test_settings: Settings) -> None:
    messages = [
        ChatMessage(
            role="user",
            content="Compare the trade-offs of SQLite vs PostgreSQL step by step.",
        )
    ]
    decision = route_request("auto", messages, test_settings)

    assert decision.category == "reasoning"
    assert decision.selected_model == "gpt-4o"
    assert decision.provider == "openai"
    assert "reasoning" in decision.reason.lower()


def test_auto_routes_general_prompt(test_settings: Settings) -> None:
    messages = [ChatMessage(role="user", content="Hello, what is the capital of France?")]
    decision = route_request("auto", messages, test_settings)

    assert decision.category == "general"
    assert decision.selected_model == "gpt-4o-mini"
    assert "defaulted to general" in decision.reason.lower()


def test_explicit_allowlisted_model(test_settings: Settings) -> None:
    messages = [ChatMessage(role="user", content="Hi")]
    decision = route_request("gemini/gemini-2.0-flash", messages, test_settings)

    assert decision.category == "explicit"
    assert decision.selected_model == "gemini/gemini-2.0-flash"
    assert decision.provider == "gemini"
    assert decision.fallback_model is None


def test_default_settings_route_categories_to_distinct_models() -> None:
    defaults = Settings(_env_file=None)
    general = route_request("auto", [ChatMessage(role="user", content="Hello there!")], defaults)
    coding = route_request(
        "auto",
        [ChatMessage(role="user", content="Debug this Python function")],
        defaults,
    )
    reasoning = route_request(
        "auto",
        [ChatMessage(role="user", content="Compare trade-offs of SQLite vs PostgreSQL step by step")],
        defaults,
    )

    assert general.category == "general" and general.selected_model == "gpt-4o-mini"
    assert coding.category == "coding" and coding.selected_model == "gemini/gemini-2.0-flash"
    assert reasoning.category == "reasoning" and reasoning.selected_model == "gpt-4o"
    assert len({general.selected_model, coding.selected_model, reasoning.selected_model}) == 3


def test_category_models_overridable_via_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GENERAL_MODEL", "gemini/gemini-2.0-flash")
    monkeypatch.setenv("CODING_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("REASONING_MODEL", "gemini/gemini-2.5-pro")

    overridden = Settings(_env_file=None)
    assert (
        route_request("auto", [ChatMessage(role="user", content="Hi")], overridden).selected_model
        == "gemini/gemini-2.0-flash"
    )
    assert (
        route_request(
            "auto",
            [ChatMessage(role="user", content="Write a Python function")],
            overridden,
        ).selected_model
        == "gpt-4o-mini"
    )
    assert (
        route_request(
            "auto",
            [ChatMessage(role="user", content="Analyze this architecture step by step")],
            overridden,
        ).selected_model
        == "gemini/gemini-2.5-pro"
    )


def test_explicit_disallowed_model_raises(test_settings: Settings) -> None:
    messages = [ChatMessage(role="user", content="Hi")]
    with pytest.raises(UnsupportedModelError):
        route_request("unknown/not-allowed-model", messages, test_settings)
