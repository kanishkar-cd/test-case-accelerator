from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from app.database.models.code_understanding import CodeUnderstandingStatus
from app.services.code_understanding.code_understanding_service import (
    CodeUnderstandingService,
)
from app.services.ingestion.storage_service import StorageService
import pytest


def _service_fixture(tmp_path):
    project_id = UUID("12345678-1234-5678-1234-567812345678")
    dependency_run_id = UUID("87654321-4321-8765-4321-876543218765")
    source_directory = tmp_path / str(project_id) / "source"
    source_directory.mkdir(parents=True)
    source_file = source_directory / "app.py"
    source_file.write_text("def hello():\n    return 'hello'\n", encoding="utf-8")

    project_repository = MagicMock()
    project_repository.get_by_id.return_value = SimpleNamespace(
        id=project_id, storage_path=str(project_id)
    )
    dependency_repository = MagicMock()
    dependency_repository.get_by_id.return_value = SimpleNamespace(
        id=dependency_run_id,
        project_id=project_id,
        status="completed",
        files=[SimpleNamespace(
            path=f"{project_id}/source/app.py",
            language="python",
            is_entry_point=True,
            imports=[],
            classes=[],
            functions=["hello"],
        )],
    )
    repository = MagicMock()
    pending_run = SimpleNamespace(id=uuid4(), status="pending", result=None)
    completed_run = SimpleNamespace(
        id=pending_run.id,
        status=CodeUnderstandingStatus.COMPLETED,
        result={"project_summary": "A greeting service"},
    )
    repository.create_run.return_value = pending_run
    repository.complete.return_value = completed_run
    agent = MagicMock()
    agent.analyze.return_value.model_dump.return_value = completed_run.result
    cache = MagicMock()
    service = CodeUnderstandingService(
        project_repository=project_repository,
        dependency_repository=dependency_repository,
        code_understanding_repository=repository,
        storage_service=StorageService(tmp_path),
        agent=agent,
        model_name="test-model",
        cache_manager=cache,
    )
    return service, cache, agent, repository, source_file, project_id, dependency_run_id


def test_code_understanding_cache_miss_executes_and_stores(tmp_path) -> None:
    service, cache, agent, repository, _, project_id, dependency_run_id = (
        _service_fixture(tmp_path)
    )
    cache.get.return_value = None
    cache.set.return_value = True

    result = service.understand(project_id, dependency_run_id)

    assert result is repository.complete.return_value
    agent.analyze.assert_called_once()
    key = cache.get.call_args_list[0].args[0]
    assert key.startswith(f"code-understanding:{project_id}:")
    assert cache.set.call_count == 2


def test_code_understanding_cache_hit_skips_agent_and_new_run(tmp_path) -> None:
    service, cache, agent, repository, _, project_id, dependency_run_id = (
        _service_fixture(tmp_path)
    )
    cached_run = SimpleNamespace(
        id=uuid4(), status=CodeUnderstandingStatus.COMPLETED,
        result={"project_summary": "Cached"},
    )
    cache.get.return_value = {
        "run_id": str(cached_run.id), "status": "completed", "result": cached_run.result
    }
    repository.get_by_id.return_value = cached_run

    result = service.understand(project_id, dependency_run_id)

    assert result is cached_run
    agent.analyze.assert_not_called()
    repository.create_run.assert_not_called()
    cache.set.assert_not_called()


def test_source_change_uses_a_new_content_addressed_key(tmp_path) -> None:
    service, cache, _, _, source_file, project_id, dependency_run_id = (
        _service_fixture(tmp_path)
    )
    cache.get.return_value = None
    cache.set.return_value = True

    service.understand(project_id, dependency_run_id)
    first_key = cache.get.call_args.args[0]
    source_file.write_text("def hello():\n    return 'changed'\n", encoding="utf-8")
    service.understand(project_id, dependency_run_id)
    second_key = cache.get.call_args.args[0]

    assert first_key != second_key


def test_failed_stage3_response_is_never_cached(tmp_path) -> None:
    service, cache, agent, _, _, project_id, dependency_run_id = (
        _service_fixture(tmp_path)
    )
    cache.get.return_value = None
    agent.analyze.side_effect = RuntimeError("provider failed")

    with pytest.raises(RuntimeError, match="provider failed"):
        service.understand(project_id, dependency_run_id)

    cache.set.assert_not_called()
