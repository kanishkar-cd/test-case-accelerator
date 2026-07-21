from unittest.mock import Mock

import httpx
import pytest
from openai import APIConnectionError, BadRequestError

from app.agents.code_understanding.agent import CodeUnderstandingResult
from app.agents.code_understanding.client import (
    MalformedStructuredResponseError,
    ResilientStructuredOutputClient,
)


def _result() -> CodeUnderstandingResult:
    return CodeUnderstandingResult(project_summary="ok", architecture="layered")


def _connection_error() -> APIConnectionError:
    return APIConnectionError(request=httpx.Request("POST", "https://provider"))


def _bad_request() -> BadRequestError:
    request = httpx.Request("POST", "https://provider")
    return BadRequestError(
        "invalid schema",
        response=httpx.Response(400, request=request),
        body={"error": "json_validate_failed"},
    )


def _call(client: ResilientStructuredOutputClient):
    return client.generate_structured(
        system_prompt="system",
        user_prompt="user",
        response_model=CodeUnderstandingResult,
    )


def test_groq_success_returns_without_fallback() -> None:
    groq, cerebras = Mock(), Mock()
    groq.generate_structured.return_value = _result()
    client = ResilientStructuredOutputClient(groq, cerebras, sleep=Mock())

    assert _call(client) == _result()
    cerebras.generate_structured.assert_not_called()


def test_groq_retry_then_success() -> None:
    groq, cerebras = Mock(), Mock()
    groq.generate_structured.side_effect = [_connection_error(), _result()]
    client = ResilientStructuredOutputClient(groq, cerebras, sleep=Mock())

    assert _call(client) == _result()
    assert groq.generate_structured.call_count == 2
    cerebras.generate_structured.assert_not_called()


def test_groq_retries_then_cerebras_succeeds_with_identical_request() -> None:
    groq, cerebras = Mock(), Mock()
    groq.generate_structured.side_effect = _connection_error()
    cerebras.generate_structured.return_value = _result()
    client = ResilientStructuredOutputClient(
        groq, cerebras, max_attempts=2, sleep=Mock()
    )

    assert _call(client) == _result()
    assert groq.generate_structured.call_count == 2
    assert cerebras.generate_structured.call_count == 1
    assert groq.generate_structured.call_args.kwargs == (
        cerebras.generate_structured.call_args.kwargs
    )


def test_both_providers_failing_surfaces_fallback_error() -> None:
    groq, cerebras = Mock(), Mock()
    groq.generate_structured.side_effect = _connection_error()
    cerebras.generate_structured.side_effect = _connection_error()
    client = ResilientStructuredOutputClient(
        groq, cerebras, max_attempts=2, sleep=Mock()
    )

    with pytest.raises(APIConnectionError):
        _call(client)


def test_http_400_does_not_retry_or_fall_back() -> None:
    groq, cerebras = Mock(), Mock()
    groq.generate_structured.side_effect = _bad_request()
    client = ResilientStructuredOutputClient(groq, cerebras, sleep=Mock())

    with pytest.raises(BadRequestError):
        _call(client)
    groq.generate_structured.assert_called_once()
    cerebras.generate_structured.assert_not_called()


def test_schema_validation_failure_does_not_retry_or_fall_back() -> None:
    groq, cerebras = Mock(), Mock()
    groq.generate_structured.side_effect = MalformedStructuredResponseError(
        "invalid structured result"
    )
    client = ResilientStructuredOutputClient(groq, cerebras, sleep=Mock())

    with pytest.raises(MalformedStructuredResponseError):
        _call(client)
    groq.generate_structured.assert_called_once()
    cerebras.generate_structured.assert_not_called()
