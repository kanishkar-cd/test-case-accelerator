"""Concrete OpenAI-compatible structured-output client for Stage 3."""

import json

from pydantic import BaseModel, ValidationError
from openai import OpenAI


class StructuredOutputClientError(RuntimeError):
    """Base error raised by the Stage 3 LLM provider boundary."""


class MalformedStructuredResponseError(StructuredOutputClientError):
    """Raised when the provider returns no validated structured output."""


class GroqStructuredOutputClient:
    """Generate structured output through Groq's OpenAI-compatible API."""

    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model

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
        )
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
            raise MalformedStructuredResponseError(
                "The LLM returned a malformed structured result"
            ) from error
