import uuid
from pathlib import Path

from app.database.models.project import Project
from app.database.repositories.project_repository import ProjectRepository
from app.services.ingestion.storage_service import StorageService


class ProjectDeletionError(RuntimeError):
    """Raised when a coordinated project deletion cannot be completed."""


class ProjectDeletionService:
    """Coordinates recoverable deletion of project records and storage."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        storage_service: StorageService,
    ) -> None:
        self._project_repository = project_repository
        self._storage_service = storage_service

    def delete_project(self, project_id: uuid.UUID) -> bool:
        project = self._project_repository.get_by_id(project_id)
        if project is None:
            return False

        project_snapshot = self._snapshot_project(project)
        staged_directory = self._storage_service.stage_project_directory_for_deletion(
            project_id
        )

        try:
            deleted_project = self._project_repository.delete(project_id)
        except Exception as error:
            self._restore_storage(project_id, staged_directory, error)
            raise

        if deleted_project is None:
            self._restore_storage(project_id, staged_directory)
            return False

        if staged_directory is not None:
            try:
                self._storage_service.delete_staged_project_directory(
                    project_id,
                    staged_directory,
                )
            except Exception as error:
                self._compensate_failed_deletion(
                    project_id,
                    project_snapshot,
                    staged_directory,
                    error,
                )
                raise ProjectDeletionError(
                    "Project deletion failed and recovery was attempted"
                ) from error

        return True

    @staticmethod
    def _snapshot_project(project: Project) -> Project:
        return Project(
            id=project.id,
            name=project.name,
            description=project.description,
            source_type=project.source_type,
            github_url=project.github_url,
            storage_path=project.storage_path,
            status=project.status,
            created_at=project.created_at,
            updated_at=project.updated_at,
        )

    def _restore_storage(
        self,
        project_id: uuid.UUID,
        staged_directory: Path | None,
        original_error: Exception | None = None,
    ) -> None:
        if staged_directory is None:
            return

        try:
            self._storage_service.restore_staged_project_directory(
                project_id,
                staged_directory,
            )
        except Exception as recovery_error:
            if original_error is None:
                raise
            original_error.add_note(
                f"Project storage recovery failed: {recovery_error}"
            )

    def _compensate_failed_deletion(
        self,
        project_id: uuid.UUID,
        project_snapshot: Project,
        staged_directory: Path,
        original_error: Exception,
    ) -> None:
        self._restore_storage(project_id, staged_directory, original_error)

        try:
            self._project_repository.create(project_snapshot)
        except Exception as recovery_error:
            original_error.add_note(
                f"Project database recovery failed: {recovery_error}"
            )
