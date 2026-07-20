import os
import json
import logging
from typing import List, Dict, Any

from groq import Groq  # Official Groq SDK

from ..schemas.test_case import TestCase
from ..schemas.enums import Category
from .prompt_builder import PromptBuilder
from .category_engine import CategoryEngine
from .priority_engine import PriorityEngine
from .deduplicator import Deduplicator
from .coverage_analyzer import CoverageAnalyzer

logger = logging.getLogger(__name__)

class TestGenerationError(RuntimeError):
    """Custom exception for errors occurring during test generation."""

class TestGenerationAgent:
    """Orchestrates the Stage 4 test‑generation pipeline.

    The agent builds a prompt from the Stage 3 payload, invokes the Groq LLM,
    parses the generated JSON into ``TestCase`` objects, and runs the subsequent
    processing engines (category classification, priority assignment, deduplication,
    and coverage analysis).
    """

    def __init__(self, model_name: str = "mixtral-8x7b-32768") -> None:
        self.model_name = model_name
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise TestGenerationError("GROQ_API_KEY environment variable is not set")
        self.client = Groq(api_key=api_key)
        # Engines are lightweight; instantiate once for reuse.
        self._prompt_builder = PromptBuilder()
        self._category_engine = CategoryEngine()
        self._priority_engine = PriorityEngine()
        self._deduplicator = Deduplicator()
        self._coverage_analyzer = CoverageAnalyzer()

    # ---------------------------------------------------------------------
    # Private helpers
    # ---------------------------------------------------------------------
    def _call_llm(self, prompt: str) -> str:
        """Send the prompt to Groq and return the raw response string.

        The call is isolated so it can be mocked in tests.  Errors from the
        SDK are wrapped in :class:`TestGenerationError` with a clear message.
        """
        try:
            logger.debug("Calling Groq model %s", self.model_name)
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=4096,
                response_format={"type": "json_object"},
            )
            raw = response.choices[0].message.content  # type: ignore[attr-defined]
            if raw is None:
                raise TestGenerationError("Groq returned an empty response")
            return raw.strip()
        except Exception as exc:  # pragma: no cover – SDK failure path
            logger.exception("Groq API call failed")
            raise TestGenerationError(f"Groq API error: {exc}") from exc

    def _parse_llm_output(self, raw_json: str) -> List[TestCase]:
        """Parse the LLM JSON output into validated ``TestCase`` models.

        The LLM is instructed to return a *pure* JSON array.  This method loads
        the JSON, validates each element with the existing Pydantic schema and
        returns the list.  Any validation error results in a ``TestGenerationError``.
        """
        try:
            data = json.loads(raw_json)
            if not isinstance(data, list):
                raise ValueError("LLM output is not a JSON array")
        except json.JSONDecodeError as exc:
            logger.exception("Failed to decode LLM JSON output")
            raise TestGenerationError("Invalid JSON returned by LLM") from exc
        except ValueError as exc:
            logger.exception("Unexpected LLM output structure")
            raise TestGenerationError(str(exc)) from exc

        test_cases: List[TestCase] = []
        for idx, item in enumerate(data, start=1):
            try:
                case = TestCase.model_validate(item)
                test_cases.append(case)
            except Exception as exc:  # pragma: no cover – validation path
                logger.exception("TestCase validation failed for element %d", idx)
                raise TestGenerationError(
                    f"Test case validation failed for element {idx}: {exc}"
                ) from exc
        return test_cases

    # ---------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------
    def generate(
        self,
        stage3_payload: Dict[str, Any],
        categories: List[str] | None = None,
    ) -> Dict[str, Any]:
        """Run the full Stage 4 pipeline.

        Parameters
        ----------
        stage3_payload:
            The JSON payload produced by Stage 3.
        categories:
            Optional list of category names that the prompt should request the LLM
            to cover.  If omitted, all known categories from the ``Category`` enum
            are used.

        Returns
        -------
        dict
            A structured result containing the generated test cases and coverage
            information.
        """
        if categories is None:
            categories = [c.value for c in Category]
        prompt = self._prompt_builder.build_prompt(stage3_payload, categories)
        logger.debug("Prompt built for test generation (length=%d)", len(prompt))

        raw_output = self._call_llm(prompt)
        logger.debug("Raw LLM output received (first 200 chars): %s", raw_output[:200])

        generated_cases = self._parse_llm_output(raw_output)
        total_generated = len(generated_cases)
        logger.info("LLM produced %d test case(s)", total_generated)

        # Category classification (pure side‑effect, keeps original list order).
        _ = self._category_engine.classify(generated_cases)

        # Priority / severity assignment.
        prioritized_cases = self._priority_engine.assign(generated_cases)

        # Deduplication.
        unique_cases = self._deduplicator.deduplicate(prioritized_cases)
        total_after_dedup = len(unique_cases)
        logger.info(
            "Deduplication reduced cases from %d to %d",
            total_generated,
            total_after_dedup,
        )

        # Coverage analysis.
        coverage_summary = self._coverage_analyzer.analyze(unique_cases)

        result = {
            "generated_test_cases": [case.model_dump() for case in unique_cases],
            "coverage_summary": coverage_summary,
            "total_generated": total_generated,
            "total_after_deduplication": total_after_dedup,
        }
        return result

__all__ = ["TestGenerationAgent", "TestGenerationError"]
