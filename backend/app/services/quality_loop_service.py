"""Iterative Stage 4-6 quality improvement orchestration."""

import logging
from collections.abc import Callable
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
        regeneration_batch_size: int = 12,
    ) -> None:
        self._generator = generator
        self._verifier = verifier
        self._evaluator = evaluator
        self._threshold = threshold
        self._max_iterations = max_iterations
        self._minimum_improvement_delta = minimum_improvement_delta
        self._regeneration_batch_size = max(1, regeneration_batch_size)

    def cache_fingerprint(self) -> dict[str, Any]:
        """Return all stable quality-loop and regeneration policy settings.

        Returns:
            JSON-compatible optimization, model, threshold, and iteration policy.
        """
        return {
            "threshold": self._threshold,
            "max_iterations": self._max_iterations,
            "minimum_improvement_delta": self._minimum_improvement_delta,
            "regeneration_batch_size": self._regeneration_batch_size,
            "regeneration_policy": "preserve-verified-update-weak-add-gaps-v1",
            "generator": self._generator.cache_fingerprint(),
            "verifier": self._verifier.cache_fingerprint(),
            "evaluator": self._evaluator.cache_fingerprint(),
        }

    def run(
        self,
        stage3_payload: dict[str, Any],
        source_files: list[dict[str, Any]],
        initial_generation: dict[str, Any] | None = None,
        initial_verification: dict[str, Any] | TestVerificationResult | None = None,
        resume_state: dict[str, Any] | None = None,
        checkpoint: Callable[[str, dict[str, Any]], None] | None = None,
        repo_root: str | None = None,
    ) -> QualityLoopResult:
        resume_state = resume_state or {}
        generation = (
            resume_state.get("generation")
            or initial_generation
            or self._generator.generate(stage3_payload)
        )
        initial_verification = resume_state.get("verification") or initial_verification
        start_iteration = max(1, int(resume_state.get("next_iteration", 1)))
        logger.info(
            "Quality optimization resume resume_point=%s iteration=%d",
            resume_state.get("resume_point", "start"), start_iteration,
        )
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
        attempted_actions: set[tuple[str, str | None, str | None, str | None]] = set()
        for iteration in range(start_iteration, self._max_iterations + 1):
            if iteration == start_iteration and initial_verification is not None:
                verification = TestVerificationResult.model_validate(
                    initial_verification
                ).model_dump(mode="json")
            else:
                verification = self._verifier.verify(cases, stage3_payload, source_files, repo_root=repo_root)
            if checkpoint is not None:
                checkpoint("verification", {
                    "generation": generation,
                    "verification": verification,
                    "next_iteration": iteration,
                    "resume_point": "evaluation",
                    "processing_status": "in_progress",
                })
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
                if self._action_key(action) not in attempted_actions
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
            coverage_unmet = evaluation.dimension_scores.coverage < self._threshold
            if evaluation.threshold_met:
                iteration_stopping_reason = "threshold_met"
            elif iteration == self._max_iterations:
                iteration_stopping_reason = "max_iterations"
            elif not remaining_actions:
                iteration_stopping_reason = "no_further_gaps_identifiable"
            elif (
                previous_score is not None
                and improvement_delta < self._minimum_improvement_delta
                and not coverage_unmet
            ):
                iteration_stopping_reason = "no_improvements"
            else:
                regeneration_requested = True
            logger.info(
                "Quality optimization iteration=%d previous_score=%s "
                "current_score=%.2f coverage=%.2f threshold=%.2f improvement_delta=%.2f "
                "remaining_weak_categories=%s regeneration_requested=%s "
                "stopping_reason=%s",
                iteration,
                previous_score,
                evaluation.overall_score,
                evaluation.dimension_scores.coverage,
                self._threshold,
                improvement_delta,
                remaining_categories,
                regeneration_requested,
                iteration_stopping_reason,
            )
            if iteration_stopping_reason is not None:
                stopping_reason = iteration_stopping_reason
                break
            previous_score = evaluation.overall_score
            attempted_actions.update(self._action_key(action) for action in remaining_actions)
            feedback_payload = dict(stage3_payload)
            feedback_payload["regeneration_plan"] = actionable_plan.model_dump(
                mode="json"
            )
            feedback_payload["existing_test_case_count"] = len(cases)
            feedback_payload["requested_regenerated_count"] = len(
                remaining_actions
            )
            improved = self._generate_regeneration_batches(
                feedback_payload, actionable_plan,
                checkpoint=checkpoint, next_iteration=iteration + 1,
                preserved_cases=preserved,
            )
            replacements = [
                TestCase.model_validate(item)
                for item in improved["generated_test_cases"]
            ]
            if not replacements:
                stopping_reason = (
                    "provider_exhausted"
                    if (improved.get("generation_reason") or "").startswith("all_providers")
                    else "no_improvements"
                )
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
            if checkpoint is not None:
                checkpoint("generation", {
                    "generation": generation,
                    "verification": None,
                    "next_iteration": iteration + 1,
                    "resume_point": "verification",
                    "processing_status": "in_progress",
                })
        final_generation = TestGenerationResult.model_validate(generation)
        final_verification = TestVerificationResult.model_validate(verification)
        initial_evaluation = history[0]
        logger.info(
            "Quality optimization exit final_exit_reason=%s iterations=%d",
            stopping_reason, iteration,
        )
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
            processing_status=(
                "partial_success" if stopping_reason == "provider_exhausted" else "completed"
            ),
            resume_point=(
                "quality_optimization" if stopping_reason == "provider_exhausted" else None
            ),
            final_exit_reason=stopping_reason,
        )

    def _generate_regeneration_batches(
        self,
        payload: dict[str, Any],
        plan: RegenerationPlan,
        *,
        checkpoint: Callable[[str, dict[str, Any]], None] | None = None,
        next_iteration: int,
        preserved_cases: list[TestCase],
    ) -> dict[str, Any]:
        actions = list(plan.actions)
        batches = [
            actions[index:index + self._regeneration_batch_size]
            for index in range(0, len(actions), self._regeneration_batch_size)
        ] or [[]]
        generated: list[dict[str, Any]] = []
        total = 0
        reason = None
        for index, actions_batch in enumerate(batches, start=1):
            batch_plan = plan.model_copy(update={"actions": actions_batch})
            batch_payload = {
                **payload,
                "regeneration_plan": batch_plan.model_dump(mode="json"),
                "requested_regenerated_count": len(actions_batch),
            }
            logger.info(
                "Quality regeneration batch=%d/%d uncovered_requirements=%d",
                index, len(batches), len(actions_batch),
            )
            result = self._generator.generate(batch_payload)
            generated.extend(result["generated_test_cases"])
            total += result["total_generated"]
            reason = reason or result.get("generation_reason")
            if checkpoint is not None and result["generated_test_cases"]:
                partial_cases = self._deduplicate(
                    [
                        *preserved_cases,
                        *[TestCase.model_validate(item) for item in generated],
                    ]
                )
                checkpoint("generation_batch", {
                    "generation": {
                        "generated_test_cases": [
                            item.model_dump(mode="json") for item in partial_cases
                        ],
                        "coverage_summary": {},
                        "total_generated": total,
                        "total_after_deduplication": len(partial_cases),
                        "generation_status": "partial_coverage_incomplete",
                        "uncovered_requirements": [],
                    },
                    "verification": None,
                    "next_iteration": next_iteration,
                    "resume_point": f"generation_batch_{index + 1}",
                    "processing_status": "in_progress",
                })
            if reason and not result["generated_test_cases"]:
                break
        cases = self._deduplicate(
            [TestCase.model_validate(item) for item in generated]
        )
        return {
            "generated_test_cases": [item.model_dump(mode="json") for item in cases],
            "coverage_summary": {},
            "total_generated": total,
            "total_after_deduplication": len(cases),
            "generation_status": "partial_coverage_incomplete" if reason else "complete",
            "generation_reason": reason,
            "uncovered_requirements": [],
        }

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
    def _action_key(action: RegenerationAction) -> tuple[str, str | None, str | None, str | None]:
        return (
            action.action.value,
            action.test_case_id or action.target_symbol,
            action.coverage_requirement,
            action.category,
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
