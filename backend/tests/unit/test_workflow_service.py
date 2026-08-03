import uuid
import threading
from concurrent.futures import Future
from unittest.mock import Mock

import pytest

from app.services.workflow_service import WorkflowError, WorkflowService


def test_workflow_runs_stages_in_order() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_run = Mock(id=uuid.uuid4())
    pipeline_run = Mock(id=uuid.uuid4())
    dependency_service = Mock()
    dependency_service.run.return_value = dependency_run
    pipeline_service = Mock()
    pipeline_service.run.return_value = pipeline_run
    security_run = Mock(status="completed")
    security_service = Mock()
    security_service.run.return_value = security_run
    workflow = WorkflowService(dependency_service, security_service, pipeline_service)

    result = workflow.run(project)

    dependency_service.run.assert_called_once_with(project.id)
    pipeline_service.run.assert_called_once_with(project.id, dependency_run.id)
    assert result.project is project
    assert result.security_scan_run is security_run
    assert result.dependency_run is dependency_run
    assert result.code_understanding_run is pipeline_run


def test_workflow_runs_security_in_parallel_and_joins_before_understanding() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_run = Mock(id=uuid.uuid4())
    security_run = Mock(status="completed")
    security_started = threading.Event()
    allow_security_to_finish = threading.Event()
    security_thread: Future[int] = Future()
    request_thread = threading.get_ident()

    def run_security(*_args, **_kwargs):
        security_thread.set_result(threading.get_ident())
        security_started.set()
        assert allow_security_to_finish.wait(timeout=2)
        return security_run

    def run_dependency(_project_id):
        assert threading.get_ident() == request_thread
        assert security_started.wait(timeout=2)
        allow_security_to_finish.set()
        return dependency_run

    security_service = Mock()
    security_service.run.side_effect = run_security
    dependency_service = Mock()
    dependency_service.run.side_effect = run_dependency
    pipeline_service = Mock()
    workflow = WorkflowService(
        dependency_service, security_service, pipeline_service
    )

    workflow.run(project)

    assert security_thread.result() != request_thread
    pipeline_service.run.assert_called_once_with(project.id, dependency_run.id)


def test_workflow_stops_when_stage_two_cannot_find_project() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_service = Mock()
    dependency_service.run.return_value = None
    pipeline_service = Mock()
    security_service = Mock()
    security_service.run.return_value = Mock(status="completed")

    with pytest.raises(WorkflowError):
        WorkflowService(dependency_service, security_service, pipeline_service).run(project)

    pipeline_service.run.assert_not_called()


def test_workflow_resume_skips_completed_dependency_run() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_run = Mock(id=uuid.uuid4(), status="completed")
    pipeline_run = Mock(id=uuid.uuid4())
    dependency_service = Mock()
    pipeline_service = Mock()
    pipeline_service.get_latest_pipeline_state.return_value = {
        "dependency_run": dependency_run,
        "understanding_run": None,
    }
    pipeline_service.run.return_value = pipeline_run
    security_run = Mock(status="completed")
    security_service = Mock()
    security_service.get_latest_run.return_value = security_run
    
    workflow = WorkflowService(dependency_service, security_service, pipeline_service)
    result = workflow.resume(project)
    
    dependency_service.run.assert_not_called()
    pipeline_service.get_latest_pipeline_state.assert_called_once_with(project.id)
    pipeline_service.run.assert_called_once_with(project.id, dependency_run.id)
    assert result.dependency_run is dependency_run


def test_workflow_resume_runs_stage_two_if_not_completed() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_run = Mock(id=uuid.uuid4(), status="failed")
    new_dependency_run = Mock(id=uuid.uuid4(), status="completed")
    pipeline_run = Mock(id=uuid.uuid4())
    dependency_service = Mock()
    dependency_service.run.return_value = new_dependency_run
    pipeline_service = Mock()
    pipeline_service.get_latest_pipeline_state.return_value = {
        "dependency_run": dependency_run,
        "understanding_run": None,
    }
    pipeline_service.run.return_value = pipeline_run
    security_run = Mock(status="completed")
    security_service = Mock()
    security_service.get_latest_run.return_value = security_run
    
    workflow = WorkflowService(dependency_service, security_service, pipeline_service)
    result = workflow.resume(project)
    
    dependency_service.run.assert_called_once_with(project.id)
    pipeline_service.run.assert_called_once_with(project.id, new_dependency_run.id)
    assert result.dependency_run is new_dependency_run


def test_workflow_force_reruns_completed_pipeline_from_stage_four() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_run = Mock(id=uuid.uuid4(), status="completed")
    pipeline_run = Mock(id=uuid.uuid4(), status="completed")
    dependency_service = Mock()
    pipeline_service = Mock()
    pipeline_service.get_latest_pipeline_state.return_value = {
        "dependency_run": dependency_run,
        "understanding_run": pipeline_run,
    }
    pipeline_service.force_rerun.return_value = pipeline_run
    security_run = Mock(status="completed")
    security_service = Mock()
    security_service.get_latest_run.return_value = security_run
    workflow = WorkflowService(
        dependency_service, security_service, pipeline_service
    )

    result = workflow.resume(
        project, start_stage="test_generation", force=True
    )

    dependency_service.run.assert_not_called()
    security_service.run.assert_not_called()
    pipeline_service.run.assert_not_called()
    pipeline_service.force_rerun.assert_called_once_with(
        project.id,
        dependency_run.id,
        start_stage="test_generation",
    )
    assert result.code_understanding_run is pipeline_run
