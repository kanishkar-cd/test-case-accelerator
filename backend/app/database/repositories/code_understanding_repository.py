"""Persistence operations for Stage 3 code-understanding runs."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.models.code_understanding import (
    CodeUnderstandingRun,
    CodeUnderstandingStatus,
)


class CodeUnderstandingRepository:
    """Manage persistence and state transitions for Stage 3 runs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_run(
        self,
        project_id: uuid.UUID,
        dependency_run_id: uuid.UUID,
        model_name: str,
        prompt_version: str,
    ) -> CodeUnderstandingRun:
        run = CodeUnderstandingRun(
            project_id=project_id,
            dependency_run_id=dependency_run_id,
            model_name=model_name,
            prompt_version=prompt_version,
            status=CodeUnderstandingStatus.PENDING,
        )
        self._session.add(run)
        self._commit_and_refresh(run)
        return run

    def get_by_id(
        self,
        run_id: uuid.UUID,
    ) -> CodeUnderstandingRun | None:
        return self._session.get(CodeUnderstandingRun, run_id)

    def get_by_project_id(
        self,
        project_id: uuid.UUID,
        skip: int = 0,
        limit: int = 100,
    ) -> list[CodeUnderstandingRun]:
        statement = (
            select(CodeUnderstandingRun)
            .where(CodeUnderstandingRun.project_id == project_id)
            .order_by(
                CodeUnderstandingRun.created_at.desc(),
                CodeUnderstandingRun.id,
            )
            .offset(skip)
            .limit(limit)
        )
        return list(self._session.scalars(statement).all())

    def get_by_dependency_run_id(
        self,
        dependency_run_id: uuid.UUID,
    ) -> list[CodeUnderstandingRun]:
        statement = (
            select(CodeUnderstandingRun)
            .where(
                CodeUnderstandingRun.dependency_run_id == dependency_run_id
            )
            .order_by(
                CodeUnderstandingRun.created_at.desc(),
                CodeUnderstandingRun.id,
            )
        )
        return list(self._session.scalars(statement).all())

    def mark_running(
        self,
        run: CodeUnderstandingRun,
    ) -> CodeUnderstandingRun:
        run.status = CodeUnderstandingStatus.RUNNING
        run.started_at = datetime.now(UTC)
        run.finished_at = None
        run.error_message = None
        self._commit_and_refresh(run)
        return run

    def complete(
        self,
        run: CodeUnderstandingRun,
        result: dict[str, Any],
    ) -> CodeUnderstandingRun:
        run.status = CodeUnderstandingStatus.COMPLETED
        run.result = result
        run.finished_at = datetime.now(UTC)
        run.error_message = None
        self._commit_and_refresh(run)
        return run

    def fail(
        self,
        run: CodeUnderstandingRun,
        error_message: str,
    ) -> CodeUnderstandingRun:
        run.status = CodeUnderstandingStatus.FAILED
        run.result = None
        run.finished_at = datetime.now(UTC)
        run.error_message = error_message
        self._commit_and_refresh(run)
        return run

    def _commit_and_refresh(self, run: CodeUnderstandingRun) -> None:
        try:
            self._session.commit()
            self._session.refresh(run)
        except SQLAlchemyError:
            self._session.rollback()
            raise
