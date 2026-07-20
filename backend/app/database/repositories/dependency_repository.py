"""Persistence operations for dependency discovery runs."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.models.dependency import DependencyRun
from app.database.models.discovered_file import DiscoveredFile
from app.schemas.file_metadata import FileMetadata


class DependencyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_run(self, project_id: uuid.UUID, project_path: str) -> DependencyRun:
        run = DependencyRun(
            project_id=project_id,
            project_path=project_path,
            status="running",
        )
        self._session.add(run)
        self._commit_and_refresh(run)
        return run

    def get_by_id(self, run_id: uuid.UUID) -> DependencyRun | None:
        return self._session.get(DependencyRun, run_id)

    def complete(self, run: DependencyRun, metadata: list[FileMetadata]) -> None:
        run.files.extend(
            DiscoveredFile(
                path=item.path,
                language=item.language,
                is_entry_point=item.is_entry_point,
                imports=item.imports,
                classes=item.classes,
                functions=item.functions,
            )
            for item in metadata
        )
        run.status = "completed"
        run.finished_at = datetime.now(UTC)
        self._commit_and_refresh(run)

    def fail(self, run: DependencyRun) -> None:
        run.status = "failed"
        run.finished_at = datetime.now(UTC)
        self._commit_and_refresh(run)

    def _commit_and_refresh(self, run: DependencyRun) -> None:
        try:
            self._session.commit()
            self._session.refresh(run)
        except SQLAlchemyError:
            self._session.rollback()
            raise
