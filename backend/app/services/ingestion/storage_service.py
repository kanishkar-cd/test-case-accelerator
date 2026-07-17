import shutil
import uuid
from pathlib import Path

from app.core.config import settings


class StorageService:
    """Manages project directories within the configured storage root."""

    def __init__(self, storage_root: Path | None = None) -> None:
        configured_root = storage_root or settings.storage_root
        self._storage_root = configured_root.expanduser().resolve()
        self._storage_root.mkdir(parents=True, exist_ok=True)

    @property
    def storage_root(self) -> Path:
        return self._storage_root

    def get_project_directory(self, project_id: uuid.UUID) -> Path:
        project_directory = self._storage_root / str(project_id)
        return self._validated_project_directory(project_directory)

    def create_project_directory(self, project_id: uuid.UUID) -> Path:
        project_directory = self.get_project_directory(project_id)
        project_directory.mkdir(parents=False, exist_ok=False)
        return project_directory

    def project_directory_exists(self, project_id: uuid.UUID) -> bool:
        project_directory = self.get_project_directory(project_id)
        return project_directory.is_dir()

    def delete_project_directory(self, project_id: uuid.UUID) -> bool:
        project_directory = self.get_project_directory(project_id)
        if not project_directory.exists():
            return False

        try:
            shutil.rmtree(project_directory)
        except FileNotFoundError:
            return False

        return True

    def _validated_project_directory(self, project_directory: Path) -> Path:
        if project_directory.is_symlink():
            raise ValueError("Project storage directory cannot be a symbolic link")

        resolved_directory = project_directory.resolve(strict=False)
        if not resolved_directory.is_relative_to(self._storage_root):
            raise ValueError("Project storage directory is outside the storage root")

        return resolved_directory
