import uuid
from unittest.mock import Mock

from app.dependencies.dependency import get_dependency_service
from app.main import app


def test_dependency_discovery_uses_project_scoped_endpoint(client) -> None:
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    service = Mock()
    service.run.return_value = Mock(id=run_id, status="completed")
    app.dependency_overrides[get_dependency_service] = lambda: service

    response = client.post(f"/projects/{project_id}/dependencies")

    assert response.status_code == 201
    assert response.json() == {"run_id": str(run_id), "status": "completed"}
    service.run.assert_called_once_with(project_id)


def test_dependency_discovery_returns_not_found_for_unknown_project(client) -> None:
    project_id = uuid.uuid4()
    service = Mock()
    service.run.return_value = None
    app.dependency_overrides[get_dependency_service] = lambda: service

    response = client.post(f"/projects/{project_id}/dependencies")

    assert response.status_code == 404
