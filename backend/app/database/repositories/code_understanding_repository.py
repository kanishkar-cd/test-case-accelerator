"""Persistence operations for Stage 3 code-understanding runs."""

import uuid
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.models.code_understanding import (
    CodeUnderstandingRun,
    CodeUnderstandingStatus,
)

logger = logging.getLogger(__name__)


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

    def get_latest_completed_by_project_id(
        self,
        project_id: uuid.UUID,
    ) -> CodeUnderstandingRun | None:
        statement = (
            select(CodeUnderstandingRun)
            .where(
                CodeUnderstandingRun.project_id == project_id,
                CodeUnderstandingRun.status == CodeUnderstandingStatus.COMPLETED,
            )
            .order_by(
                CodeUnderstandingRun.created_at.desc(),
                CodeUnderstandingRun.id.desc(),
            )
            .limit(1)
        )
        return self._session.scalar(statement)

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

    def save_quality_optimization(
        self,
        run: CodeUnderstandingRun,
        optimization: dict[str, Any],
    ) -> CodeUnderstandingRun:
        """Atomically persist Stage 4-6 optimization without replacing Stage 3 data."""
        result = dict(run.result or {})
        result.update(
            {
                "test_generation": optimization["test_generation"],
                "test_verification": optimization["test_verification"],
                "quality_evaluation": optimization["quality_evaluation"],
                "quality_optimization": optimization,
            }
        )
        if optimization.get("processing_status") != "partial_success":
            result.pop("quality_checkpoint", None)
        run.result = result
        self._commit_and_refresh(run, method="save_quality_optimization")
        return run

    def save_quality_checkpoint(
        self, run: CodeUnderstandingRun, checkpoint: dict[str, Any]
    ) -> CodeUnderstandingRun:
        """Persist resumable Stage 6 progress without discarding completed stages."""
        result = dict(run.result or {})
        result["quality_checkpoint"] = checkpoint
        if checkpoint.get("generation") is not None:
            result["test_generation"] = checkpoint["generation"]
        if checkpoint.get("verification") is not None:
            result["test_verification"] = checkpoint["verification"]
        run.result = result
        self._commit_and_refresh(run, method="save_quality_checkpoint")
        return run

    def save_test_generation(
        self,
        run: CodeUnderstandingRun,
        generation: dict[str, Any],
    ) -> CodeUnderstandingRun:
        """Persist Stage 4 and invalidate artifacts derived from an older suite."""
        result = dict(run.result or {})
        result["test_generation"] = generation
        for key in (
            "test_verification",
            "quality_evaluation",
            "quality_optimization",
        ):
            result.pop(key, None)
        run.result = result
        self._commit_and_refresh(run, method="save_test_generation")
        return run

    def save_test_verification(
        self,
        run: CodeUnderstandingRun,
        verification: dict[str, Any],
    ) -> CodeUnderstandingRun:
        """Persist Stage 5 without replacing Stage 3 or Stage 4 artifacts."""
        result = dict(run.result or {})
        result["test_verification"] = verification
        result.pop("quality_evaluation", None)
        result.pop("quality_optimization", None)
        run.result = result
        self._commit_and_refresh(run, method="save_test_verification")
        return run

    def save_stage3_result(
        self,
        run: CodeUnderstandingRun,
        result: dict[str, Any],
    ) -> CodeUnderstandingRun:
        run.result = result
        self._commit_and_refresh(run, method="save_stage3_result")
        return run

    def fail(
        self,
        run: CodeUnderstandingRun,
        error_message: str,
    ) -> CodeUnderstandingRun:
        run.status = CodeUnderstandingStatus.FAILED
        # Retain run.result to support resume capability
        run.finished_at = datetime.now(UTC)
        run.error_message = error_message
        self._commit_and_refresh(run)
        return run

    def _commit_and_refresh(
        self, run: CodeUnderstandingRun, *, method: str = "state_transition"
    ) -> None:
        try:
            self._session.commit()
            self._session.refresh(run)
        except SQLAlchemyError:
            self._session.rollback()
            logger.exception(
                "Repository database failure method=%s entity=CodeUnderstandingRun "
                "entity_id=%s",
                method,
                run.id,
            )
            raise
