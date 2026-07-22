from unittest.mock import Mock

from app.schemas.test_quality import QualityEvaluation
from app.services.quality_loop_service import QualityLoopService


def _case(case_id, title):
    return {
        "id": case_id,
        "title": title,
        "description": title,
        "category": "functional",
        "priority": "medium",
        "severity": "minor",
        "steps": [title],
        "expected_results": [f"{title} succeeds"],
    }


def _generation(cases):
    return {
        "generated_test_cases": cases,
        "coverage_summary": {
            "requirement_coverage": 0.0,
            "category_coverage": 10.0,
        },
        "total_generated": len(cases),
        "total_after_deduplication": len(cases),
    }


def _verification(statuses):
    results = [
        {
            "test_case_id": case_id,
            "status": status,
            "confidence": 0.9,
            "evidence": [],
            "findings": [],
        }
        for case_id, status in statuses.items()
    ]
    return {
        "results": results,
        "summary": {
            "verified": list(statuses.values()).count("Verified"),
            "partial": list(statuses.values()).count("Partial"),
            "failed": list(statuses.values()).count("Failed"),
        },
        "total_verified": list(statuses.values()).count("Verified"),
    }


def _evaluation(score, iteration, improve=None, replace=None, missing=None):
    return QualityEvaluation.model_validate(
        {
            "overall_score": score,
            "dimension_scores": {
                "coverage": score,
                "correctness": score,
                "traceability": score,
                "completeness": score,
                "duplicates": score,
                "maintainability": score,
                "category_coverage": score,
            },
            "recommendations": ["Improve weak tests"] if score < 90 else [],
            "feedback": {
                "weak_dimensions": ["correctness"] if score < 90 else [],
                "improve_test_case_ids": improve or [],
                "replace_test_case_ids": replace or [],
                "missing_categories": missing or [],
                "instructions": ["Improve weak tests"] if score < 90 else [],
            },
            "threshold_met": score >= 90,
            "iteration": iteration,
        }
    )


def test_loop_preserves_verified_and_regenerates_only_weak_cases() -> None:
    initial = [
        _case("TC-1", "Verified case"),
        _case("TC-2", "Partial case"),
        _case("TC-3", "Failed case"),
    ]
    replacements = [
        _case("TC-2", "Improved partial"),
        _case("TC-4", "Replacement failed"),
    ]
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    generator.generate.return_value = _generation(replacements)
    verifier.verify.side_effect = [
        _verification({"TC-1": "Verified", "TC-2": "Partial", "TC-3": "Failed"}),
        _verification({"TC-1": "Verified", "TC-2": "Verified", "TC-4": "Verified"}),
    ]
    evaluator.evaluate.side_effect = [
        _evaluation(70, 1, ["TC-2"], ["TC-3"]),
        _evaluation(95, 2),
    ]
    service = QualityLoopService(
        generator, verifier, evaluator, threshold=90, max_iterations=3
    )

    result = service.run({}, [], _generation(initial))

    assert result.iterations == 2
    assert result.quality_evaluation.overall_score == 95
    assert result.stopping_reason == "threshold_met"
    assert [item.overall_score for item in result.evaluation_history] == [70, 95]
    assert result.improvement_metrics.score_delta == 25
    assert result.improvement_metrics.verified_delta == 2
    assert result.iteration_summaries[1].preserved == 1
    assert result.iteration_summaries[1].regenerated == 2
    final_ids = [case.id for case in result.test_generation.generated_test_cases]
    assert final_ids == ["TC-1", "TC-2", "TC-4"]
    feedback_payload = generator.generate.call_args.args[0]
    actions = feedback_payload["regeneration_plan"]["actions"]
    assert [item["test_case_id"] for item in actions] == ["TC-2", "TC-3"]
    assert feedback_payload["existing_test_case_count"] == 3
    assert feedback_payload["requested_regenerated_count"] == 2
    assert "test_cases_to_improve" not in feedback_payload


def test_loop_stops_at_configured_iteration_limit() -> None:
    cases = [_case("TC-1", "Weak case")]
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    generator.generate.return_value = _generation([_case("TC-2", "Still weak")])
    verifier.verify.side_effect = [
        _verification({"TC-1": "Partial"}),
        _verification({"TC-2": "Partial"}),
    ]
    evaluator.evaluate.side_effect = [_evaluation(50, 1), _evaluation(60, 2)]
    service = QualityLoopService(
        generator, verifier, evaluator, threshold=90, max_iterations=2
    )

    result = service.run({}, [], _generation(cases))

    assert result.iterations == 2
    assert result.quality_evaluation.threshold_met is False
    assert result.stopping_reason == "max_iterations"
    assert generator.generate.call_count == 1


def test_loop_stops_after_one_regeneration_when_no_actionable_work_remains(
    caplog,
) -> None:
    cases = [_case("TC-1", "Weak case")]
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    generator.generate.return_value = _generation([_case("TC-2", "Improved")])
    verifier.verify.side_effect = [
        _verification({"TC-1": "Partial"}),
        _verification({"TC-2": "Verified"}),
    ]
    evaluator.evaluate.side_effect = [_evaluation(70, 1), _evaluation(88, 2)]
    service = QualityLoopService(
        generator, verifier, evaluator, threshold=90, max_iterations=3
    )

    result = service.run({}, [], _generation(cases))

    assert result.iterations == 2
    assert result.stopping_reason == "no_further_gaps_identifiable"
    assert generator.generate.call_count == 1
    assert "previous_score=70.0" in caplog.text
    assert "current_score=88.00" in caplog.text
    assert "regeneration_requested=False" in caplog.text


def test_loop_never_requests_same_missing_category_twice() -> None:
    cases = [_case("TC-1", "Weak case")]
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    generator.generate.return_value = _generation([_case("TC-1", "Improved")])
    verifier.verify.side_effect = [
        _verification({"TC-1": "Partial"}),
        _verification({"TC-1": "Partial"}),
    ]
    evaluator.evaluate.side_effect = [
        _evaluation(70, 1, missing=["security"]),
        _evaluation(75, 2, missing=["security"]),
    ]
    service = QualityLoopService(
        generator, verifier, evaluator, threshold=90, max_iterations=3
    )

    result = service.run({}, [], _generation(cases))

    assert result.stopping_reason == "no_further_gaps_identifiable"
    assert generator.generate.call_count == 1
    plan = generator.generate.call_args.args[0]["regeneration_plan"]
    assert plan["missing_categories"] == ["security"]


def test_loop_uses_initial_verification_and_stops_when_no_replacements() -> None:
    cases = [_case("TC-1", "Weak case")]
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    generator.generate.return_value = _generation([])
    evaluator.evaluate.return_value = _evaluation(50, 1)
    service = QualityLoopService(
        generator, verifier, evaluator, threshold=90, max_iterations=3
    )

    result = service.run(
        {},
        [],
        _generation(cases),
        initial_verification=_verification({"TC-1": "Partial"}),
    )

    assert result.stopping_reason == "no_improvements"
    assert result.optimized_test_cases[0].id == "TC-1"
    verifier.verify.assert_not_called()


def test_loop_resumes_from_persisted_verification_without_repeating_it() -> None:
    cases = [_case("TC-1", "Verified case")]
    generation = _generation(cases)
    verification = _verification({"TC-1": "Verified"})
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    evaluator.evaluate.return_value = _evaluation(95, 2)
    checkpoints = []
    service = QualityLoopService(generator, verifier, evaluator, threshold=90)

    result = service.run(
        {}, [], resume_state={
            "generation": generation,
            "verification": verification,
            "next_iteration": 2,
            "resume_point": "evaluation",
        }, checkpoint=lambda phase, payload: checkpoints.append((phase, payload)),
    )

    assert result.stopping_reason == "threshold_met"
    assert result.iterations == 2
    verifier.verify.assert_not_called()
    generator.generate.assert_not_called()
    assert checkpoints[0][0] == "verification"


def test_quality_loop_returns_partial_success_when_generation_providers_exhausted() -> None:
    cases = [_case("TC-1", "Weak case")]
    generator, verifier, evaluator = Mock(), Mock(), Mock()
    generator.generate.return_value = {
        **_generation([]),
        "generation_status": "partial_coverage_incomplete",
        "generation_reason": "all_providers_rate_limited",
        "uncovered_requirements": [{"symbol": "target"}],
    }
    evaluator.evaluate.return_value = _evaluation(50, 1)
    service = QualityLoopService(generator, verifier, evaluator, threshold=90)

    result = service.run(
        {}, [], _generation(cases),
        initial_verification=_verification({"TC-1": "Partial"}),
    )

    assert result.processing_status == "partial_success"
    assert result.stopping_reason == "provider_exhausted"
    assert result.final_exit_reason == "provider_exhausted"
    assert result.optimized_test_cases[0].id == "TC-1"
