import uuid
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
    workflow = WorkflowService(dependency_service, pipeline_service)

    result = workflow.run(project)

    dependency_service.run.assert_called_once_with(project.id)
    pipeline_service.run.assert_called_once_with(project.id, dependency_run.id)
    assert result.project is project
    assert result.dependency_run is dependency_run
    assert result.code_understanding_run is pipeline_run


def test_workflow_stops_when_stage_two_cannot_find_project() -> None:
    project = Mock(id=uuid.uuid4())
    dependency_service = Mock()
    dependency_service.run.return_value = None
    pipeline_service = Mock()

    with pytest.raises(WorkflowError):
        WorkflowService(dependency_service, pipeline_service).run(project)

    pipeline_service.run.assert_not_called()
