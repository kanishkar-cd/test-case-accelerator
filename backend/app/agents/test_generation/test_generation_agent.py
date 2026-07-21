"""Stage 4 test-generation orchestration."""

import json
import logging
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from ...schemas.enums import Category
from ...schemas.test_case import TestCase, TestCaseBatch
from .category_engine import CategoryEngine
from .coverage_analyzer import CoverageAnalyzer
from .deduplicator import Deduplicator
from .priority_engine import PriorityEngine
from .prompt_builder import PromptBuilder

logger = logging.getLogger(__name__)


class TestGenerationError(RuntimeError):
    """Raised when Stage 4 cannot produce a valid result."""


class StructuredTestGenerationClient(Protocol):
    def generate_structured(self, *, system_prompt: str, user_prompt: str,
                            response_model: type[BaseModel]) -> BaseModel: ...


class TestGenerationAgent:
    """Generate and post-process test cases from a Stage 3 artifact."""

    def __init__(self, model_name: str = "mixtral-8x7b-32768", *,
                 client: StructuredTestGenerationClient | None = None,
                 prompt_builder: PromptBuilder | None = None,
                 category_engine: CategoryEngine | None = None,
                 priority_engine: PriorityEngine | None = None,
                 deduplicator: Deduplicator | None = None,
                 coverage_analyzer: CoverageAnalyzer | None = None) -> None:
        self.model_name = model_name  # Retained for source compatibility.
        self._client = client
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._category_engine = category_engine or CategoryEngine()
        self._priority_engine = priority_engine or PriorityEngine()
        self._deduplicator = deduplicator or Deduplicator()
        self._coverage_analyzer = coverage_analyzer or CoverageAnalyzer()

    def _call_llm(self, prompt: str) -> str:
        if self._client is None:
            raise TestGenerationError("A test-generation client is required")
        try:
            response = self._client.generate_structured(
                system_prompt="Generate test cases as valid JSON.",
                user_prompt=prompt,
                response_model=TestCaseBatch,
            )
            return TestCaseBatch.model_validate(response).model_dump_json()
        except TestGenerationError:
            raise
        except Exception as error:
            logger.exception("Test-generation provider failed")
            raise TestGenerationError("Test-generation provider failed") from error

    def _parse_llm_output(self, raw_json: str) -> list[TestCase]:
        try:
            data = json.loads(raw_json)
            if isinstance(data, list):  # Compatibility with early Stage 4 clients.
                data = {"test_cases": data}
            return TestCaseBatch.model_validate(data).test_cases
        except (json.JSONDecodeError, TypeError, ValidationError) as error:
            raise TestGenerationError("Invalid test-generation JSON") from error

    def generate(self, stage3_payload: dict[str, Any],
                 categories: list[str] | None = None) -> dict[str, Any]:
        requested = (
            [category.value for category in Category]
            if categories is None
            else categories
        )
        prompt = self._prompt_builder.build_prompt(stage3_payload, requested)
        generated = self._parse_llm_output(self._call_llm(prompt))
        total_generated = len(generated)
        self._category_engine.classify(generated)  # Advisory; preserve case.category.
        prioritized = self._priority_engine.assign(generated)
        unique = self._deduplicator.deduplicate(prioritized)
        return {
            "generated_test_cases": [case.model_dump(mode="json") for case in unique],
            "coverage_summary": self._coverage_analyzer.analyze(unique),
            "total_generated": total_generated,
            "total_after_deduplication": len(unique),
        }


__all__ = ["TestGenerationAgent", "TestGenerationError"]
