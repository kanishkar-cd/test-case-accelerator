from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from app.agents.code_understanding.agent import CodeUnderstandingResult
from app.agents.code_understanding.client import (
    GroqStructuredOutputClient,
    MalformedStructuredResponseError,
)
from app.core.config import settings
from app.core.config import (
    LLMProviderConfigurationError,
    validate_llm_provider_configuration,
)
from app.dependencies.code_understanding import get_code_understanding_agent


def test_structured_output_client_returns_parsed_response() -> None:
    parsed = CodeUnderstandingResult(
        project_summary="Example",
        architecture="Layered",
    )
    sdk_client = Mock()
    sdk_client.chat.completions.create.return_value = Mock(
        choices=[Mock(message=Mock(content=parsed.model_dump_json()))]
    )
    client = GroqStructuredOutputClient(sdk_client, "configured-model")

    response = client.generate_structured(
        system_prompt="system",
        user_prompt="user",
        response_model=CodeUnderstandingResult,
    )

    assert response == parsed
    request = sdk_client.chat.completions.create.call_args.kwargs
    assert request["model"] == "configured-model"
    assert request["messages"][0] == {"role": "system", "content": "system"}
    assert request["messages"][1]["content"].startswith("user")
    assert "Required JSON schema" in request["messages"][1]["content"]
    assert request["response_format"] == {"type": "json_object"}


def test_structured_output_client_rejects_malformed_response(caplog) -> None:
    sdk_client = Mock()
    sdk_client.chat.completions.create.return_value = Mock(
        choices=[Mock(message=Mock(content="{}"))]
    )
    client = GroqStructuredOutputClient(sdk_client, "configured-model")

    with pytest.raises(MalformedStructuredResponseError):
        client.generate_structured(
            system_prompt="system",
            user_prompt="user",
            response_model=CodeUnderstandingResult,
        )

    assert "Invalid raw structured provider response: {}" in caplog.text


def test_structured_output_client_rejects_invalid_json() -> None:
    sdk_client = Mock()
    sdk_client.chat.completions.create.return_value = Mock(
        choices=[Mock(message=Mock(content="not-json"))]
    )
    client = GroqStructuredOutputClient(sdk_client, "configured-model")

    with pytest.raises(MalformedStructuredResponseError):
        client.generate_structured(
            system_prompt="system",
            user_prompt="user",
            response_model=CodeUnderstandingResult,
        )


def test_structured_output_client_rejects_missing_choice() -> None:
    sdk_client = Mock()
    sdk_client.chat.completions.create.return_value = Mock(choices=[])
    client = GroqStructuredOutputClient(sdk_client, "configured-model")

    with pytest.raises(MalformedStructuredResponseError):
        client.generate_structured(
            system_prompt="system",
            user_prompt="user",
            response_model=CodeUnderstandingResult,
        )


def test_agent_provider_configures_groq_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "groq_model", "configured-groq-model")

    agent = get_code_understanding_agent()
    provider = agent._client

    assert provider._model == "configured-groq-model"
    assert str(provider._client.base_url) == "https://api.groq.com/openai/v1/"


def test_agent_provider_rejects_empty_groq_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", SecretStr(""))

    with pytest.raises(RuntimeError, match="GROQ_API_KEY is required"):
        get_code_understanding_agent()


def test_valid_cerebras_model_configures_distinct_fallback(monkeypatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("groq-key"))
    monkeypatch.setattr(settings, "groq_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(settings, "cerebras_api_key", SecretStr("cerebras-key"))
    monkeypatch.setattr(settings, "cerebras_model", "gpt-oss-120b")

    provider = get_code_understanding_agent()._client

    assert provider._primary._model == "openai/gpt-oss-20b"
    assert provider._fallback._model == "gpt-oss-120b"
    assert str(provider._fallback._client.base_url) == "https://api.cerebras.ai/v1/"


def test_invalid_cerebras_model_raises_configuration_error(monkeypatch) -> None:
    monkeypatch.setattr(settings, "cerebras_model", "llama-3.3-70b")

    with pytest.raises(
        LLMProviderConfigurationError, match="Invalid Cerebras model configuration"
    ):
        validate_llm_provider_configuration(settings)
