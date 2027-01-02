from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.integrations.ai.base import AIProviderError
from app.integrations.ai.factory import get_ai_provider
from app.integrations.ai.gemini import GeminiProvider


def test_gemini_provider_generates_response(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.ai.gemini.settings.gemini_api_key",
        "test-api-key",
    )

    mock_client = MagicMock()
    mock_client.__enter__.return_value.interactions.create.return_value = (
        SimpleNamespace(output_text="  Procurement summary  ")
    )

    client_factory = MagicMock(return_value=mock_client)
    monkeypatch.setattr(
        "app.integrations.ai.gemini.genai.Client",
        client_factory,
    )
    monkeypatch.setattr(
        "app.integrations.ai.gemini.settings.gemini_model",
        "gemini-2.5-flash",
    )
    monkeypatch.setattr(
        "app.integrations.ai.gemini.settings.ai_request_timeout_seconds",
        30,
    )

    result = GeminiProvider().generate_response(
        system_instruction="You are a procurement assistant.",
        prompt="Summarize pending purchase orders.",
    )

    assert result == "Procurement summary"

    client_factory.assert_called_once_with(api_key="test-api-key")
    mock_client.__enter__.return_value.interactions.create.assert_called_once_with(
        model="gemini-2.5-flash",
        input="Summarize pending purchase orders.",
        system_instruction="You are a procurement assistant.",
        store=False,
        timeout=30,
    )
    mock_client.__exit__.assert_called_once()


def test_gemini_provider_rejects_missing_api_key(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.ai.gemini.settings.gemini_api_key",
        None,
    )
    client_factory = MagicMock()
    monkeypatch.setattr(
        "app.integrations.ai.gemini.genai.Client",
        client_factory,
    )

    with pytest.raises(AIProviderError, match="not configured"):
        GeminiProvider().generate_response(
            system_instruction="System",
            prompt="Question",
        )

    client_factory.assert_not_called()


def test_gemini_provider_rejects_empty_response(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.ai.gemini.settings.gemini_api_key",
        "test-api-key",
    )

    mock_client = MagicMock()
    mock_client.__enter__.return_value.interactions.create.return_value = (
        SimpleNamespace(output_text="   ")
    )
    monkeypatch.setattr(
        "app.integrations.ai.gemini.genai.Client",
        MagicMock(return_value=mock_client),
    )

    with pytest.raises(AIProviderError, match="empty response"):
        GeminiProvider().generate_response(
            system_instruction="System",
            prompt="Question",
        )


def test_gemini_provider_wraps_provider_failure(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.ai.gemini.settings.gemini_api_key",
        "test-api-key",
    )

    mock_client = MagicMock()
    mock_client.__enter__.return_value.interactions.create.side_effect = (
        RuntimeError("Internal provider detail")
    )
    monkeypatch.setattr(
        "app.integrations.ai.gemini.genai.Client",
        MagicMock(return_value=mock_client),
    )

    with pytest.raises(
        AIProviderError,
        match="temporarily unavailable",
    ) as exc_info:
        GeminiProvider().generate_response(
            system_instruction="System",
            prompt="Question",
        )

    assert "Internal provider detail" not in str(exc_info.value)


def test_factory_returns_gemini_provider(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.ai.factory.settings.ai_provider",
        "gemini",
    )

    assert isinstance(get_ai_provider(), GeminiProvider)


def test_factory_rejects_unsupported_provider(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.ai.factory.settings.ai_provider",
        "unsupported",
    )

    with pytest.raises(AIProviderError, match="Unsupported AI provider"):
        get_ai_provider()
