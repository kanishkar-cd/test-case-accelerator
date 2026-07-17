import os
import uuid
from pathlib import Path

import pytest

from app.services.ingestion.storage_service import StorageService


def test_create_project_directory(tmp_path: Path) -> None:
    service = StorageService(tmp_path)
    project_id = uuid.uuid4()

    directory = service.create_project_directory(project_id)

    assert directory == tmp_path.resolve() / str(project_id)
    assert directory.is_dir()


def test_delete_project_directory(tmp_path: Path) -> None:
    service = StorageService(tmp_path)
    project_id = uuid.uuid4()
    directory = service.create_project_directory(project_id)
    (directory / "file.py").write_text("content", encoding="utf-8")

    assert service.delete_project_directory(project_id) is True
    assert not directory.exists()


def test_stage_project_directory(tmp_path: Path) -> None:
    service = StorageService(tmp_path)
    project_id = uuid.uuid4()
    directory = service.create_project_directory(project_id)

    staged = service.stage_project_directory_for_deletion(project_id)

    assert staged == tmp_path.resolve() / f".deleting-{project_id}"
    assert staged is not None and staged.is_dir()
    assert not directory.exists()


def test_restore_staged_project_directory(tmp_path: Path) -> None:
    service = StorageService(tmp_path)
    project_id = uuid.uuid4()
    directory = service.create_project_directory(project_id)
    staged = service.stage_project_directory_for_deletion(project_id)
    assert staged is not None

    service.restore_staged_project_directory(project_id, staged)

    assert directory.is_dir()
    assert not staged.exists()


def test_rejects_path_outside_storage_root(tmp_path: Path) -> None:
    service = StorageService(tmp_path / "storage")

    with pytest.raises(ValueError, match="outside the storage root"):
        service._validated_storage_directory(tmp_path / "outside")


def test_rejects_symbolic_link_project_directory(tmp_path: Path) -> None:
    service = StorageService(tmp_path / "storage")
    project_id = uuid.uuid4()
    outside = tmp_path / "outside"
    outside.mkdir()
    project_link = service.storage_root / str(project_id)

    try:
        os.symlink(outside, project_link, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Symbolic links are unavailable: {error}")

    with pytest.raises(ValueError, match="symbolic link"):
        service.get_project_directory(project_id)
