"""Concrete OpenAI-compatible structured-output client for Stage 3."""

import json
import logging
import os
import time
from collections.abc import Callable

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    BadRequestError,
    RateLimitError,
)
from pydantic import BaseModel, ValidationError
from openai import OpenAI

logger = logging.getLogger(__name__)


class StructuredOutputClientError(RuntimeError):
    """Base error raised by the Stage 3 LLM provider boundary."""


class MalformedStructuredResponseError(StructuredOutputClientError):
    """Raised when the provider returns no validated structured output."""


class GroqStructuredOutputClient:
    """Generate structured output through Groq's OpenAI-compatible API."""

    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model
        try:
            self._max_completion_tokens = int(
                os.getenv("MAX_COMPLETION_TOKENS", "4096")
            )
        except ValueError as error:
            raise ValueError("MAX_COMPLETION_TOKENS must be an integer") from error
        if self._max_completion_tokens <= 0:
            raise ValueError("MAX_COMPLETION_TOKENS must be greater than zero")

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> BaseModel:
        schema = json.dumps(
            response_model.model_json_schema(),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        provider = self._provider_name()
        logger.info(
            "Structured-output request provider=%s model=%s prompt_length=%d "
            "schema_length=%d max_completion_tokens=%d",
            provider,
            self._model,
            len(system_prompt) + len(user_prompt),
            len(schema),
            self._max_completion_tokens,
        )
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": (f"{user_prompt}\n\nRequired JSON schema:\n{schema}"),
                    },
                ],
                response_format={"type": "json_object"},
                max_completion_tokens=self._max_completion_tokens,
            )
        except BadRequestError as error:
            logger.error(
                "Structured-output provider=%s model=%s rejected response "
                "metadata=%s failed_generation=%s",
                provider,
                self._model,
                getattr(error, "body", None),
                self._raw_error_response(error),
            )
            raise
        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as error:
            raise MalformedStructuredResponseError(
                "The LLM returned no structured result"
            ) from error
        if content is None:
            raise MalformedStructuredResponseError(
                "The LLM returned no structured result"
            )
        try:
            return response_model.model_validate_json(content)
        except ValidationError as error:
            choice = response.choices[0]
            logger.error("Invalid raw structured provider response: %s", content)
            logger.error(
                "Structured response validation metadata provider=%s model=%s "
                "finish_reason=%s usage=%s response_id=%s provider_metadata=%s",
                provider,
                self._model,
                getattr(choice, "finish_reason", None),
                getattr(response, "usage", None),
                getattr(response, "id", None),
                {
                    "system_fingerprint": getattr(
                        response, "system_fingerprint", None
                    ),
                    "service_tier": getattr(response, "service_tier", None),
                },
            )
            raise MalformedStructuredResponseError(
                "The LLM returned a malformed structured result"
            ) from error

    def _provider_name(self) -> str:
        base_url = str(getattr(self._client, "base_url", "")).casefold()
        if "cerebras" in base_url:
            return "cerebras"
        if "groq" in base_url:
            return "groq"
        return "openai-compatible"

    @staticmethod
    def _raw_error_response(error: BadRequestError) -> object:
        body = getattr(error, "body", None)
        if body is not None:
            if isinstance(body, dict):
                detail = body.get("error", body)
                if isinstance(detail, dict) and "failed_generation" in detail:
                    return detail["failed_generation"]
            return body
        response = getattr(error, "response", None)
        return getattr(response, "text", None) or str(error)


def is_transient_provider_error(error: Exception) -> bool:
    """Return whether an error represents temporary provider unavailability."""
    if isinstance(error, (RateLimitError, APIConnectionError, APITimeoutError)):
        return True
    return isinstance(error, APIStatusError) and error.status_code >= 500


class ResilientStructuredOutputClient:
    """Apply deterministic retry and provider failover to structured requests."""

    def __init__(
        self,
        primary: GroqStructuredOutputClient,
        fallback: GroqStructuredOutputClient | None,
        *,
        primary_name: str = "groq",
        fallback_name: str = "cerebras",
        max_attempts: int = 3,
        retry_base_delay: float = 0.25,
        max_retry_delay: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self._primary = primary
        self._fallback = fallback
        # Retain introspection compatibility with the original provider client.
        self._model = primary._model
        self._client = primary._client
        self._primary_name = primary_name
        self._fallback_name = fallback_name
        self._max_attempts = max_attempts
        self._retry_base_delay = retry_base_delay
        self._max_retry_delay = max_retry_delay
        self._sleep = sleep

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> BaseModel:
        request = {
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "response_model": response_model,
        }
        try:
            return self._attempt_provider(
                self._primary, self._primary_name, request, self._max_attempts
            )
        except Exception as error:
            if not is_transient_provider_error(error) or self._fallback is None:
                raise
            logger.warning(
                "Switching structured-output provider from %s to %s after %s",
                self._primary_name,
                self._fallback_name,
                type(error).__name__,
            )
        return self._attempt_provider(self._fallback, self._fallback_name, request, 1)

    def _attempt_provider(
        self,
        provider: GroqStructuredOutputClient,
        provider_name: str,
        request: dict[str, object],
        attempts: int,
    ) -> BaseModel:
        logger.info("Selected structured-output provider: %s", provider_name)
        for attempt in range(1, attempts + 1):
            try:
                result = provider.generate_structured(**request)
                logger.info("Final structured-output provider used: %s", provider_name)
                return result
            except Exception as error:
                logger.warning(
                    "Structured-output provider %s attempt %d/%d failed: %s",
                    provider_name,
                    attempt,
                    attempts,
                    type(error).__name__,
                )
                if not is_transient_provider_error(error) or attempt == attempts:
                    raise
                delay = min(
                    self._retry_base_delay * (2 ** (attempt - 1)),
                    self._max_retry_delay,
                )
                logger.info(
                    "Retrying structured-output provider %s (attempt %d/%d)",
                    provider_name,
                    attempt + 1,
                    attempts,
                )
                self._sleep(delay)
        raise AssertionError("Provider attempt loop did not return or raise")
