"""Stage 6 AI test-suite quality evaluation with deterministic fallback."""

from __future__ import annotations

import json
from typing import Any, Protocol

from pydantic import BaseModel

from app.schemas.enums import Category
from app.schemas.test_case import TestCase
from app.schemas.test_quality import (
    QualityDimensionScores,
    QualityEvaluation,
    QualityFeedback,
    RegenerationAction,
    RegenerationActionType,
    RegenerationPlan,
)
from app.schemas.test_verification import TestVerificationResult, VerificationStatus


class TestQualityEvaluationError(RuntimeError):
    """Raised when Stage 6 inputs cannot be evaluated."""


class StructuredQualityClient(Protocol):
    def generate_structured(
        self, *, system_prompt: str, user_prompt: str, response_model: type[BaseModel]
    ) -> BaseModel: ...


class TestQualityEvaluationAgent:
    def __init__(self, *, client: StructuredQualityClient | None = None) -> None:
        self._client = client

    def evaluate(
        self,
        test_cases: list[TestCase] | list[dict[str, Any]],
        verification: TestVerificationResult | dict[str, Any],
        stage3_payload: dict[str, Any],
        *,
        threshold: float,
        iteration: int,
    ) -> QualityEvaluation:
        cases = [TestCase.model_validate(case) for case in test_cases]
        verified = TestVerificationResult.model_validate(verification)
        baseline = self._deterministic(cases, verified, stage3_payload)
        evaluation = baseline
        if self._client is not None:
            try:
                response = self._client.generate_structured(
                    system_prompt=(
                        "Evaluate this test suite for coverage, correctness, traceability, "
                        "completeness, boundary coverage, negative testing, security, "
                        "performance, maintainability, and duplicate quality. "
                        "Return actionable structured feedback and identify only cases that "
                        "need improvement or replacement."
                    ),
                    user_prompt=json.dumps(
                        {
                            "test_cases": [
                                case.model_dump(mode="json") for case in cases
                            ],
                            "verification": verified.model_dump(mode="json"),
                            "code_understanding": stage3_payload,
                            "deterministic_baseline": baseline.model_dump(mode="json"),
                        }
                    ),
                    response_model=QualityEvaluation,
                )
                evaluation = QualityEvaluation.model_validate(response)
            except Exception:
                evaluation = baseline
        normalized = evaluation.model_copy(
            update={
                "threshold_met": evaluation.overall_score >= threshold,
                "iteration": iteration,
            }
        )
        return normalized.model_copy(
            update={
                "regeneration_plan": self._build_regeneration_plan(
                    cases, verified, normalized.overall_score, threshold
                )
            }
        )

    @staticmethod
    def _build_regeneration_plan(
        cases: list[TestCase],
        verification: TestVerificationResult,
        score: float,
        threshold: float,
    ) -> RegenerationPlan:
        weak = [
            item.test_case_id
            for item in verification.results
            if item.status == VerificationStatus.PARTIAL
        ]
        failed = [
            item.test_case_id
            for item in verification.results
            if item.status == VerificationStatus.FAILED
        ]
        present = {case.category.value for case in cases}
        missing = [item.value for item in Category if item.value not in present]
        actions = [
            RegenerationAction(
                action=RegenerationActionType.ADD, category=category
            )
            for category in missing
        ]
        actions.extend(
            RegenerationAction(
                action=RegenerationActionType.UPDATE, test_case_id=case_id
            )
            for case_id in [*weak, *failed]
        )
        rationale = []
        if missing:
            rationale.append("Add tests for uncovered categories")
        if weak:
            rationale.append("Update partially verified test cases")
        if failed:
            rationale.append("Replace failed test cases")
        return RegenerationPlan(
            current_score=score,
            threshold=threshold,
            missing_categories=missing,
            weak_test_cases=weak,
            failed_test_cases=failed,
            actions=actions,
            rationale=rationale,
        )

    def _deterministic(
        self,
        cases: list[TestCase],
        verification: TestVerificationResult,
        stage3: dict[str, Any],
    ) -> QualityEvaluation:
        total = len(cases)
        statuses = {item.test_case_id: item.status for item in verification.results}
        correctness = self._percentage(
            sum(
                1
                if statuses.get(case.id) == VerificationStatus.VERIFIED
                else 0.5
                if statuses.get(case.id) == VerificationStatus.PARTIAL
                else 0
                for case in cases
            ),
            total,
        )
        traceability = self._percentage(
            sum(bool(case.traceability) for case in cases), total
        )
        completeness = self._percentage(
            sum(
                bool(case.steps and any(item.strip() for item in case.expected_results))
                for case in cases
            ),
            total,
        )
        keys = {
            (" ".join(case.title.casefold().split()), tuple(case.steps))
            for case in cases
        }
        duplicates = self._percentage(len(keys), total)
        maintainability = self._percentage(
            sum(bool(case.title.strip()) and len(case.steps) <= 12 for case in cases),
            total,
        )
        category_coverage = self._percentage(
            len({case.category for case in cases}), len(Category)
        )
        category_scores = {
            category: 100.0 if any(case.category == category for case in cases) else 0.0
            for category in (
                Category.BOUNDARY,
                Category.NEGATIVE,
                Category.SECURITY,
                Category.PERFORMANCE,
            )
        }
        targets = len(stage3.get("test_targets", [])) or total
        covered_targets = len(
            {
                (case.traceability or {}).get("symbol")
                for case in cases
                if (case.traceability or {}).get("symbol")
            }
        )
        coverage = min(100.0, self._percentage(covered_targets or total, targets))
        dimensions = QualityDimensionScores(
            coverage=coverage,
            correctness=correctness,
            traceability=traceability,
            completeness=completeness,
            duplicates=duplicates,
            maintainability=maintainability,
            category_coverage=category_coverage,
            boundary_coverage=category_scores[Category.BOUNDARY],
            negative_testing=category_scores[Category.NEGATIVE],
            security=category_scores[Category.SECURITY],
            performance=category_scores[Category.PERFORMANCE],
            duplicate_quality=duplicates,
        )
        requested_scores = {
            "coverage": dimensions.coverage,
            "correctness": dimensions.correctness,
            "traceability": dimensions.traceability,
            "completeness": dimensions.completeness,
            "boundary_coverage": dimensions.boundary_coverage,
            "negative_testing": dimensions.negative_testing,
            "security": dimensions.security,
            "performance": dimensions.performance,
            "maintainability": dimensions.maintainability,
            "duplicate_quality": dimensions.duplicate_quality,
        }
        overall = round(sum(requested_scores.values()) / len(requested_scores), 2)
        partial = [
            item.test_case_id
            for item in verification.results
            if item.status == VerificationStatus.PARTIAL
        ]
        failed = [
            item.test_case_id
            for item in verification.results
            if item.status == VerificationStatus.FAILED
        ]
        present = {case.category.value for case in cases}
        missing = [
            category.value for category in Category if category.value not in present
        ]
        weak = [name for name, score in requested_scores.items() if score < 90]
        recommendations = [f"Improve {name.replace('_', ' ')}" for name in weak]
        return QualityEvaluation(
            overall_score=overall,
            dimension_scores=dimensions,
            recommendations=recommendations,
            feedback=QualityFeedback(
                weak_dimensions=weak,
                improve_test_case_ids=partial,
                replace_test_case_ids=failed,
                missing_categories=missing,
                instructions=recommendations,
            ),
            threshold_met=False,
            iteration=1,
        )

    @staticmethod
    def _percentage(value: float, total: int) -> float:
        return round((value / total) * 100, 2) if total else 0.0
