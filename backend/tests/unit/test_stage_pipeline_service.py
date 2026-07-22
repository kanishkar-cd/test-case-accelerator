import uuid
from unittest.mock import Mock

import pytest

from app.services.code_understanding.code_understanding_service import (
    CodeUnderstandingRunNotFoundError,
    CodeUnderstandingRunNotReadyError,
    CodeUnderstandingService,
)


def _service_with_run(run):
    service = object.__new__(CodeUnderstandingService)
    service._code_understanding_repository = Mock()
    service._code_understanding_repository.get_by_id.return_value = run
    service._test_generation_agent = Mock()
    return service


def test_standalone_generation_reuses_only_stage_three_artifact() -> None:
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    run = Mock(
        project_id=project_id,
        status="completed",
        result={
            "project_summary": "Example",
            "architecture": "Layered",
            "test_generation": {"old": "output"},
            "test_verification": {"old": "output"},
        },
    )
    service = _service_with_run(run)
    service._test_generation_agent.generate.return_value = {"generated_test_cases": []}

    result = service.generate_test_cases(project_id, run_id)

    assert result == {"generated_test_cases": []}
    service._test_generation_agent.generate.assert_called_once_with(
        {"project_summary": "Example", "architecture": "Layered"}
    )
    service._code_understanding_repository.save_test_generation.assert_called_once_with(
        run,
        {"generated_test_cases": []},
    )


def test_standalone_stage_rejects_unknown_run() -> None:
    service = _service_with_run(None)

    with pytest.raises(CodeUnderstandingRunNotFoundError):
        service.generate_test_cases(uuid.uuid4(), uuid.uuid4())


def test_standalone_stage_rejects_run_owned_by_another_project() -> None:
    run = Mock(project_id=uuid.uuid4(), status="completed", result={})
    service = _service_with_run(run)

    with pytest.raises(CodeUnderstandingRunNotReadyError):
        service.generate_test_cases(uuid.uuid4(), uuid.uuid4())


def test_understand_and_pipeline_select_expected_orchestration_mode() -> None:
    service = object.__new__(CodeUnderstandingService)
    service._execute_understanding = Mock(return_value="run")
    project_id = uuid.uuid4()
    dependency_run_id = uuid.uuid4()

    assert service.understand(project_id, dependency_run_id) == "run"
    service._execute_understanding.assert_called_with(
        project_id, dependency_run_id, include_pipeline=False
    )

    assert service.run(project_id, dependency_run_id) == "run"
    service._execute_understanding.assert_called_with(
        project_id, dependency_run_id, include_pipeline=True
    )
