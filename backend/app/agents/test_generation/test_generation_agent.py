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
from .traceability_mapper import TraceabilityMapper
from .lifecycle_detector import LifecycleDetector

logger = logging.getLogger(__name__)

TEST_GENERATION_SYSTEM_PROMPT = (
    "Return only one valid JSON object matching the supplied JSON schema exactly. "
    "Do not include markdown, code fences, comments, or explanatory text. Preserve "
    "every required field, use only enum values allowed by the schema, and do not "
    "include additional properties."
)
TEST_GENERATION_RESPONSE_MODEL = TestCaseBatch
STAGE3_CONTEXT_FIELDS = frozenset(
    {
        "project_summary",
        "architecture",
        "components",
        "entrypoints",
        "api_endpoints",
        "data_models",
        "business_rules",
        "execution_flows",
        "external_dependencies",
        "test_targets",
        "ambiguities",
        "analyzed_files",
    }
)
REGENERATION_CONTEXT_FIELDS = frozenset(
    {"project_summary", "business_rules", "api_endpoints", "execution_flows"}
)


class TestGenerationError(RuntimeError):
    """Raised when Stage 4 cannot produce a valid result."""


class StructuredTestGenerationClient(Protocol):
    def generate_structured(
        self, *, system_prompt: str, user_prompt: str, response_model: type[BaseModel]
    ) -> BaseModel: ...


class TestGenerationAgent:
    """Generate and post-process test cases from a Stage 3 artifact."""

    def __init__(
        self,
        model_name: str = "mixtral-8x7b-32768",
        *,
        client: StructuredTestGenerationClient | None = None,
        prompt_builder: PromptBuilder | None = None,
        category_engine: CategoryEngine | None = None,
        priority_engine: PriorityEngine | None = None,
        deduplicator: Deduplicator | None = None,
        coverage_analyzer: CoverageAnalyzer | None = None,
        traceability_mapper: TraceabilityMapper | None = None,
        lifecycle_detector: LifecycleDetector | None = None,
    ) -> None:
        self.model_name = model_name  # Retained for source compatibility.
        self._client = client
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._category_engine = category_engine or CategoryEngine()
        self._priority_engine = priority_engine or PriorityEngine()
        self._deduplicator = deduplicator or Deduplicator()
        self._coverage_analyzer = coverage_analyzer or CoverageAnalyzer()
        self._traceability_mapper = traceability_mapper or TraceabilityMapper()
        self._lifecycle_detector = lifecycle_detector or LifecycleDetector()

    def _call_llm(self, prompt: str) -> str:
        if self._client is None:
            raise TestGenerationError("A test-generation client is required")
        try:
            logger.info(
                "Invoking structured test generation prompt_length=%d "
                "response_model=%s",
                len(prompt),
                TEST_GENERATION_RESPONSE_MODEL.__name__,
            )
            response = self._client.generate_structured(
                system_prompt=TEST_GENERATION_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_model=TEST_GENERATION_RESPONSE_MODEL,
            )
            return TEST_GENERATION_RESPONSE_MODEL.model_validate(
                response
            ).model_dump_json()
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

    def generate(
        self, stage3_payload: dict[str, Any], categories: list[str] | None = None
    ) -> dict[str, Any]:
        requested = (
            [category.value for category in (
                Category.POSITIVE, Category.NEGATIVE, Category.BOUNDARY,
                Category.SECURITY, Category.EXCEPTION_INTEGRATION,
            )]
            if categories is None
            else categories
        )
        is_regeneration = "regeneration_plan" in stage3_payload
        if is_regeneration and categories is None:
            requested = stage3_payload["regeneration_plan"].get(
                "missing_categories", []
            )
        legacy_categories = {
            "functional": "positive", "regression": "positive",
            "performance": "boundary", "edge_case": "boundary",
            "validation": "negative", "integration": "exception/integration",
            "exception": "exception/integration",
        }
        requested = [legacy_categories.get(item, item) for item in requested]
        context_fields = (
            REGENERATION_CONTEXT_FIELDS
            if is_regeneration
            else STAGE3_CONTEXT_FIELDS
        )
        prompt_payload = {
            "stage3_context": {
                key: value
                for key, value in stage3_payload.items()
                if key in context_fields
            }
        }
        if is_regeneration:
            prompt_payload["regeneration_plan"] = stage3_payload[
                "regeneration_plan"
            ]
            prompt_payload["existing_test_case_count"] = stage3_payload.get(
                "existing_test_case_count", 0
            )
            prompt_payload["requested_regenerated_count"] = stage3_payload.get(
                "requested_regenerated_count",
                len(prompt_payload["regeneration_plan"].get("actions", [])),
            )
        lifecycle_behaviors = (
            []
            if is_regeneration
            else self._lifecycle_detector.detect(stage3_payload)
        )
        if lifecycle_behaviors:
            prompt_payload["detected_lifecycle_behaviors"] = lifecycle_behaviors
        prompt = self._prompt_builder.build_prompt(prompt_payload, requested)
        generated = self._parse_llm_output(self._call_llm(prompt))
        logger.info(
            "Test generation completed existing_test_cases=%d "
            "requested_regenerated_cases=%d generated_cases=%d",
            prompt_payload.get("existing_test_case_count", 0),
            prompt_payload.get("requested_regenerated_count", 0),
            len(generated),
        )
        total_generated = len(generated)
        generated = self._lifecycle_detector.filter_supported(
            generated, lifecycle_behaviors
        )
        categorized = self._category_engine.assign(generated)
        prioritized = self._priority_engine.assign(categorized)
        unique = self._deduplicator.deduplicate(prioritized)
        traced = self._traceability_mapper.map(unique, stage3_payload)
        return {
            "generated_test_cases": [case.model_dump(mode="json") for case in traced],
            "coverage_summary": self._coverage_analyzer.analyze(traced),
            "total_generated": total_generated,
            "total_after_deduplication": len(traced),
        }


__all__ = ["TestGenerationAgent", "TestGenerationError"]
