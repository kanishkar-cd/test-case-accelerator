import uuid
from unittest.mock import Mock

from openai import APIConnectionError

from app.agents.code_understanding.agent import CodeUnderstandingResult
from app.dependencies.code_understanding import get_code_understanding_service
from app.main import app
from app.services.code_understanding.code_understanding_service import (
    DependencyRunNotFoundError,
    DependencyRunNotReadyError,
    ProjectNotFoundError,
)


def test_successful_understanding_run(client) -> None:
    project_id = uuid.uuid4()
    dependency_run_id = uuid.uuid4()
    run_id = uuid.uuid4()
    result = CodeUnderstandingResult(
        project_summary="Example project",
        architecture="Layered architecture",
    )
    service = Mock()
    service.run.return_value = Mock(
        id=run_id,
        status="completed",
        result=result.model_dump(mode="json"),
    )
    app.dependency_overrides[get_code_understanding_service] = lambda: service

    response = client.post(
        f"/projects/{project_id}/understand",
        json={"dependency_run_id": str(dependency_run_id)},
    )

    assert response.status_code == 201
    assert response.json()["run_id"] == str(run_id)
    assert response.json()["status"] == "completed"
    assert response.json()["result"]["project_summary"] == "Example project"
    service.run.assert_called_once_with(project_id, dependency_run_id)


def test_understanding_returns_not_found_for_invalid_project(client) -> None:
    service = Mock()
    service.run.side_effect = ProjectNotFoundError("Project not found")
    app.dependency_overrides[get_code_understanding_service] = lambda: service

    response = client.post(
        f"/projects/{uuid.uuid4()}/understand",
        json={"dependency_run_id": str(uuid.uuid4())},
    )

    assert response.status_code == 404


def test_understanding_requires_completed_dependency_run(client) -> None:
    service = Mock()
    service.run.side_effect = DependencyRunNotReadyError(
        "Dependency run must be completed before code understanding"
    )
    app.dependency_overrides[get_code_understanding_service] = lambda: service

    response = client.post(
        f"/projects/{uuid.uuid4()}/understand",
        json={"dependency_run_id": str(uuid.uuid4())},
    )

    assert response.status_code == 409


def test_understanding_returns_not_found_for_missing_dependency_run(client) -> None:
    service = Mock()
    service.run.side_effect = DependencyRunNotFoundError(
        "Dependency run not found"
    )
    app.dependency_overrides[get_code_understanding_service] = lambda: service

    response = client.post(
        f"/projects/{uuid.uuid4()}/understand",
        json={"dependency_run_id": str(uuid.uuid4())},
    )

    assert response.status_code == 404


def test_understanding_maps_llm_failure_to_bad_gateway(client) -> None:
    service = Mock()
    service.run.side_effect = APIConnectionError(request=Mock())
    app.dependency_overrides[get_code_understanding_service] = lambda: service

    response = client.post(
        f"/projects/{uuid.uuid4()}/understand",
        json={"dependency_run_id": str(uuid.uuid4())},
    )

    assert response.status_code == 502
    assert response.json() == {"detail": "Code-understanding provider failed"}
