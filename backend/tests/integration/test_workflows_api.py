import uuid
from unittest.mock import Mock

from app.dependencies.project import get_github_clone_service, get_upload_service
from app.dependencies.workflow import get_workflow_service
from app.main import app
from app.services.workflow_service import WorkflowResult


def _workflow_result(project):
    security_run = Mock(
        id=uuid.uuid4(),
        project_id=project.id,
        status="completed",
        summary={"total_findings": 0},
        error_message=None,
        retry_count=0,
        created_at=project.created_at,
        started_at=None,
        finished_at=None,
        findings=[],
    )
    dependency_run = Mock(id=uuid.uuid4(), status="completed")
    pipeline_run = Mock(
        id=uuid.uuid4(),
        status="completed",
        result={"project_summary": "Example", "architecture": "Layered"},
    )
    return WorkflowResult(project, security_run, dependency_run, pipeline_run)


def test_github_workflow_runs_stages_one_through_five(client, project_factory) -> None:
    project = project_factory()
    clone_service = Mock()
    clone_service.clone_project.return_value = project
    workflow_service = Mock()
    workflow_service.run.return_value = _workflow_result(project)
    app.dependency_overrides[get_github_clone_service] = lambda: clone_service
    app.dependency_overrides[get_workflow_service] = lambda: workflow_service

    response = client.post(
        "/workflows/github",
        json={
            "github_url": "https://github.com/openai/example",
            "name": "Example",
            "description": "Project",
        },
    )

    assert response.status_code == 201
    assert response.json()["project"]["id"] == str(project.id)
    assert response.json()["dependency"]["status"] == "completed"
    assert response.json()["pipeline"]["result"]["project_summary"] == "Example"
    workflow_service.run.assert_called_once_with(project)


def test_upload_workflow_runs_stages_one_through_five(client, project_factory) -> None:
    project = project_factory()
    upload_service = Mock()
    upload_service.upload_project.return_value = project
    workflow_service = Mock()
    workflow_service.run.return_value = _workflow_result(project)
    app.dependency_overrides[get_upload_service] = lambda: upload_service
    app.dependency_overrides[get_workflow_service] = lambda: workflow_service

    response = client.post(
        "/workflows/upload",
        data={"name": "Example", "description": "Project"},
        files={"uploaded_file": ("project.zip", b"zip-content", "application/zip")},
    )

    assert response.status_code == 201
    assert response.json()["project"]["id"] == str(project.id)
    workflow_service.run.assert_called_once_with(project)


def test_openapi_exposes_workflow_and_independent_stage_routes(client) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "/workflows/upload" in paths
    assert "/workflows/github" in paths
    assert "/projects/upload" in paths
    assert "/projects/{project_id}/dependencies" in paths
    assert "/projects/{project_id}/understand" in paths
    assert "/projects/{project_id}/generate-test-cases" in paths
    assert "/projects/{project_id}/verify-test-cases" in paths
