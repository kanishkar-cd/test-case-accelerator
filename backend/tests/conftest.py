import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.database.models.project import Project, ProjectSourceType, ProjectStatus
from app.main import app


@pytest.fixture
def project_factory() -> Callable[..., Project]:
    def create_project(**overrides: object) -> Project:
        values: dict[str, object] = {
            "id": uuid.UUID("12345678-1234-5678-1234-567812345678"),
            "name": "Example project",
            "description": "Project description",
            "source_type": ProjectSourceType.ZIP,
            "github_url": None,
            "storage_path": "/storage/projects/example",
            "status": ProjectStatus.UPLOADED,
            "created_at": datetime(2026, 1, 1, tzinfo=UTC),
            "updated_at": datetime(2026, 1, 1, tzinfo=UTC),
        }
        values.update(overrides)
        return Project(**values)

    return create_project


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
