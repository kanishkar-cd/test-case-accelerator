import shutil
import stat
import uuid
import zipfile
from pathlib import Path

from fastapi import UploadFile

from app.database.models.project import Project, ProjectSourceType, ProjectStatus
from app.database.repositories.project_repository import ProjectRepository
from app.services.ingestion.storage_service import StorageService


class UploadService:
    """Coordinates persistence and extraction of uploaded ZIP projects."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        storage_service: StorageService,
    ) -> None:
        self._project_repository = project_repository
        self._storage_service = storage_service

    def upload_project(
        self,
        uploaded_file: UploadFile,
        name: str,
        description: str | None = None,
    ) -> Project:
        self._validate_zip(uploaded_file)

        project_id = uuid.uuid4()
        project_directory = self._storage_service.create_project_directory(project_id)

        try:
            archive_path = project_directory / "archive.zip"
            source_directory = project_directory / "source"

            self._persist_archive(uploaded_file, archive_path)
            self._extract_archive(archive_path, source_directory)

            project = Project(
                id=project_id,
                name=name,
                description=description,
                source_type=ProjectSourceType.ZIP,
                github_url=None,
                storage_path=str(project_directory),
                status=ProjectStatus.UPLOADED,
            )
            return self._project_repository.create(project)
        except Exception as error:
            self._cleanup_project_directory(project_id, error)
            raise

    @staticmethod
    def _validate_zip(uploaded_file: UploadFile) -> None:
        uploaded_file.file.seek(0)
        is_zip_archive = zipfile.is_zipfile(uploaded_file.file)
        uploaded_file.file.seek(0)

        if not is_zip_archive:
            raise zipfile.BadZipFile("Uploaded file is not a valid ZIP archive")

    @staticmethod
    def _persist_archive(uploaded_file: UploadFile, archive_path: Path) -> None:
        uploaded_file.file.seek(0)
        with archive_path.open("wb") as destination:
            shutil.copyfileobj(uploaded_file.file, destination)

    def _extract_archive(self, archive_path: Path, destination: Path) -> None:
        destination.mkdir(parents=False, exist_ok=False)

        with zipfile.ZipFile(archive_path) as archive:
            self._validate_archive_members(archive, destination)
            archive.extractall(destination)

    @staticmethod
    def _validate_archive_members(
        archive: zipfile.ZipFile,
        destination: Path,
    ) -> None:
        resolved_destination = destination.resolve()

        for member in archive.infolist():
            normalized_name = member.filename.replace("\\", "/")
            member_path = Path(normalized_name)
            resolved_member = (resolved_destination / member_path).resolve()

            if member_path.is_absolute() or not resolved_member.is_relative_to(
                resolved_destination
            ):
                raise zipfile.BadZipFile(
                    f"Archive member escapes the project directory: {member.filename}"
                )

            unix_mode = member.external_attr >> 16
            if stat.S_ISLNK(unix_mode):
                raise zipfile.BadZipFile(
                    f"Archive contains a symbolic link: {member.filename}"
                )

    def _cleanup_project_directory(
        self,
        project_id: uuid.UUID,
        original_error: Exception,
    ) -> None:
        try:
            self._storage_service.delete_project_directory(project_id)
        except Exception as cleanup_error:
            original_error.add_note(f"Project storage cleanup failed: {cleanup_error}")
