"""Iterative Stage 4-6 quality improvement orchestration."""

import logging
from typing import Any

from app.agents.quality_evaluation.agent import TestQualityEvaluationAgent
from app.agents.semantic_verification.agent import TestVerificationAgent
from app.agents.test_generation.test_generation_agent import TestGenerationAgent
from app.schemas.test_case import TestCase, TestGenerationResult
from app.schemas.test_quality import (
    QualityImprovementMetrics,
    QualityIterationSummary,
    QualityLoopResult,
    RegenerationAction,
    RegenerationActionType,
    RegenerationPlan,
)
from app.schemas.test_verification import TestVerificationResult, VerificationStatus

logger = logging.getLogger(__name__)


class QualityLoopService:
    def __init__(
        self,
        generator: TestGenerationAgent,
        verifier: TestVerificationAgent,
        evaluator: TestQualityEvaluationAgent,
        *,
        threshold: float = 90,
        max_iterations: int = 3,
        minimum_improvement_delta: float = 2,
    ) -> None:
        self._generator = generator
        self._verifier = verifier
        self._evaluator = evaluator
        self._threshold = threshold
        self._max_iterations = max_iterations
        self._minimum_improvement_delta = minimum_improvement_delta

    def run(
        self,
        stage3_payload: dict[str, Any],
        source_files: list[dict[str, Any]],
        initial_generation: dict[str, Any] | None = None,
        initial_verification: dict[str, Any] | TestVerificationResult | None = None,
    ) -> QualityLoopResult:
        generation = initial_generation or self._generator.generate(stage3_payload)
        cases = [
            TestCase.model_validate(item) for item in generation["generated_test_cases"]
        ]
        history = []
        summaries = []
        regeneration_plans = []
        stopping_reason = "max_iterations"
        preserved_count = 0
        regenerated_count = 0
        previous_score: float | None = None
        attempted_categories: set[str] = set()
        attempted_test_ids: set[str] = set()
        for iteration in range(1, self._max_iterations + 1):
            if iteration == 1 and initial_verification is not None:
                verification = TestVerificationResult.model_validate(
                    initial_verification
                ).model_dump(mode="json")
            else:
                verification = self._verifier.verify(cases, stage3_payload, source_files)
            evaluation = self._evaluator.evaluate(
                cases,
                verification,
                stage3_payload,
                threshold=self._threshold,
                iteration=iteration,
            )
            history.append(evaluation)
            improvement_delta = (
                0.0
                if previous_score is None
                else round(evaluation.overall_score - previous_score, 2)
            )
            summary = TestVerificationResult.model_validate(verification).summary
            summaries.append(
                QualityIterationSummary(
                    iteration=iteration,
                    overall_score=evaluation.overall_score,
                    verified=summary.verified,
                    partial=summary.partial,
                    failed=summary.failed,
                    preserved=preserved_count,
                    regenerated=regenerated_count,
                    threshold_met=evaluation.threshold_met,
                )
            )
            status_by_id = {
                item["test_case_id"]: item["status"] for item in verification["results"]
            }
            preserved = [
                case
                for case in cases
                if status_by_id.get(case.id) == VerificationStatus.VERIFIED
            ]
            weak = [case for case in cases if case not in preserved]
            plan = evaluation.regeneration_plan or self._legacy_plan(
                evaluation, weak
            )
            remaining_actions = [
                action
                for action in plan.actions
                if (
                    action.action == RegenerationActionType.ADD
                    and action.category not in attempted_categories
                )
                or (
                    action.action == RegenerationActionType.UPDATE
                    and action.test_case_id not in attempted_test_ids
                )
            ]
            remaining_categories = [
                action.category
                for action in remaining_actions
                if action.action == RegenerationActionType.ADD
                and action.category is not None
            ]
            remaining_ids = {
                action.test_case_id
                for action in remaining_actions
                if action.action == RegenerationActionType.UPDATE
            }
            actionable_plan = plan.model_copy(
                update={
                    "missing_categories": remaining_categories,
                    "weak_test_cases": [
                        item for item in plan.weak_test_cases if item in remaining_ids
                    ],
                    "failed_test_cases": [
                        item for item in plan.failed_test_cases if item in remaining_ids
                    ],
                    "actions": remaining_actions,
                }
            )
            regeneration_plans.append(actionable_plan)
            regeneration_requested = False
            iteration_stopping_reason: str | None = None
            if evaluation.threshold_met:
                iteration_stopping_reason = "threshold_met"
            elif (
                previous_score is not None
                and improvement_delta < self._minimum_improvement_delta
            ):
                iteration_stopping_reason = "no_improvements"
            elif not remaining_actions:
                iteration_stopping_reason = "no_improvements"
            elif iteration == self._max_iterations:
                iteration_stopping_reason = "max_iterations"
            else:
                regeneration_requested = True
            logger.info(
                "Quality optimization iteration=%d previous_score=%s "
                "current_score=%.2f improvement_delta=%.2f "
                "remaining_weak_categories=%s regeneration_requested=%s "
                "stopping_reason=%s",
                iteration,
                previous_score,
                evaluation.overall_score,
                improvement_delta,
                remaining_categories,
                regeneration_requested,
                iteration_stopping_reason,
            )
            if iteration_stopping_reason is not None:
                stopping_reason = iteration_stopping_reason
                break
            previous_score = evaluation.overall_score
            attempted_categories.update(remaining_categories)
            attempted_test_ids.update(
                action.test_case_id
                for action in remaining_actions
                if action.test_case_id is not None
            )
            feedback_payload = dict(stage3_payload)
            feedback_payload["regeneration_plan"] = actionable_plan.model_dump(
                mode="json"
            )
            feedback_payload["existing_test_case_count"] = len(cases)
            feedback_payload["requested_regenerated_count"] = len(
                remaining_actions
            )
            improved = self._generator.generate(feedback_payload)
            replacements = [
                TestCase.model_validate(item)
                for item in improved["generated_test_cases"]
            ]
            if not replacements:
                stopping_reason = "no_improvements"
                break
            preserved_count = len(preserved)
            regenerated_count = len(replacements)
            cases = self._deduplicate([*preserved, *replacements])
            generation = {
                **improved,
                "generated_test_cases": [
                    case.model_dump(mode="json") for case in cases
                ],
                "total_after_deduplication": len(cases),
            }
        final_generation = TestGenerationResult.model_validate(generation)
        final_verification = TestVerificationResult.model_validate(verification)
        initial_evaluation = history[0]
        return QualityLoopResult(
            test_generation=final_generation,
            test_verification=verification,
            quality_evaluation=evaluation,
            iterations=iteration,
            optimized_test_cases=final_generation.generated_test_cases,
            evaluation_history=history,
            iteration_summaries=summaries,
            improvement_metrics=QualityImprovementMetrics(
                initial_score=initial_evaluation.overall_score,
                final_score=evaluation.overall_score,
                score_delta=round(
                    evaluation.overall_score - initial_evaluation.overall_score, 2
                ),
                initial_verified=summaries[0].verified,
                final_verified=final_verification.summary.verified,
                verified_delta=final_verification.summary.verified
                - summaries[0].verified,
            ),
            stopping_reason=stopping_reason,
            initial_score=initial_evaluation.overall_score,
            final_score=evaluation.overall_score,
            regeneration_plans=regeneration_plans,
            optimized_test_suite=final_generation.generated_test_cases,
        )

    def _legacy_plan(self, evaluation, weak: list[TestCase]) -> RegenerationPlan:
        """Support injected evaluators that predate deterministic plans."""
        weak_ids = [case.id for case in weak]
        failed = set(evaluation.feedback.replace_test_case_ids)
        return RegenerationPlan(
            current_score=evaluation.overall_score,
            threshold=self._threshold,
            missing_categories=evaluation.feedback.missing_categories,
            weak_test_cases=[item for item in weak_ids if item not in failed],
            failed_test_cases=[item for item in weak_ids if item in failed],
            actions=[
                *[
                    RegenerationAction(
                        action=RegenerationActionType.ADD, category=category
                    )
                    for category in evaluation.feedback.missing_categories
                ],
                *[
                    RegenerationAction(
                        action=RegenerationActionType.UPDATE, test_case_id=case_id
                    )
                    for case_id in weak_ids
                ],
            ],
            rationale=[],
        )

    @staticmethod
    def _deduplicate(cases: list[TestCase]) -> list[TestCase]:
        result = []
        seen_ids, seen_titles, seen_steps = set(), set(), set()
        for case in cases:
            title = " ".join(case.title.casefold().split())
            steps = tuple(" ".join(item.casefold().split()) for item in case.steps)
            if case.id in seen_ids or title in seen_titles or steps in seen_steps:
                continue
            seen_ids.add(case.id)
            seen_titles.add(title)
            seen_steps.add(steps)
            result.append(case)
        return result
