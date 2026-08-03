"""Application-level orchestration for the complete workflow."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.database.models.code_understanding import CodeUnderstandingRun
from app.database.models.dependency import DependencyRun
from app.database.models.project import Project
from app.database.models.security_scan import SecurityScanRun
from app.services.code_understanding.code_understanding_service import (
    CodeUnderstandingService,
)
from app.services.dependency.dependency_service import DependencyService
from app.services.security_scan import SecurityScanService


class WorkflowError(RuntimeError):
    """Raised when a workflow stage does not produce its required artifact."""


@dataclass(frozen=True)
class WorkflowResult:
    project: Project
    security_scan_run: SecurityScanRun
    dependency_run: DependencyRun
    code_understanding_run: CodeUnderstandingRun


class WorkflowService:
    """Continue an ingested Stage 1 project through Stages 2-5."""

    def __init__(
        self,
        dependency_service: DependencyService,
        security_scan_service: SecurityScanService,
        code_understanding_service: CodeUnderstandingService,
    ) -> None:
        self._dependency_service = dependency_service
        self._security_scan_service = security_scan_service
        self._code_understanding_service = code_understanding_service

    def run(self, project: Project) -> WorkflowResult:
        security_scan_run, dependency_run = self._run_discovery_branches(project.id)
        if dependency_run is None:
            raise WorkflowError("Project was not available for dependency discovery")
        if security_scan_run is None:
            raise WorkflowError("Project was not available for security scanning")
        code_understanding_run = self._code_understanding_service.run(
            project.id, dependency_run.id
        )
        return WorkflowResult(
            project=project,
            security_scan_run=security_scan_run,
            dependency_run=dependency_run,
            code_understanding_run=code_understanding_run,
        )

    def resume(
        self,
        project: Project,
        *,
        start_stage: str | None = None,
        force: bool = False,
    ) -> WorkflowResult:
        import logging
        logger = logging.getLogger(__name__)
        logger.info("Pipeline resumed.")
        logger.info("Skipping completed Stage 1.")
        
        state = self._code_understanding_service.get_latest_pipeline_state(project.id)
        dependency_run = state.get("dependency_run")
        security_scan_run = self._security_scan_service.get_latest_run(project.id)

        dependency_complete = (
            dependency_run is not None and dependency_run.status == "completed"
        )
        security_complete = (
            security_scan_run is not None and security_scan_run.status == "completed"
        )
        if dependency_complete:
            logger.info("Skipping completed Dependency Discovery.")
        if security_complete:
            logger.info("Skipping completed Security Scan.")

        if not dependency_complete and not security_complete:
            security_scan_run, dependency_run = self._run_discovery_branches(
                project.id, resume_security=True
            )
        elif not dependency_complete:
            dependency_run = self._dependency_service.run(project.id)
        elif not security_complete:
            security_scan_run = self._security_scan_service.run(
                project.id, resume_failed=True
            )

        if dependency_run is None:
            raise WorkflowError("Project was not available for dependency discovery")
        if security_scan_run is None:
            raise WorkflowError("Project was not available for security scanning")

        if force:
            if start_stage != "test_generation":
                raise WorkflowError(
                    "Forced resume currently requires start_stage=test_generation"
                )
            code_understanding_run = (
                self._code_understanding_service.force_rerun(
                    project.id,
                    dependency_run.id,
                    start_stage=start_stage,
                )
            )
        elif start_stage is not None:
            raise WorkflowError("start_stage requires force=true")
        else:
            code_understanding_run = self._code_understanding_service.run(
                project.id, dependency_run.id
            )
        return WorkflowResult(
            project=project,
            security_scan_run=security_scan_run,
            dependency_run=dependency_run,
            code_understanding_run=code_understanding_run,
        )

    def _run_discovery_branches(
        self, project_id, *, resume_security: bool = False
    ) -> tuple[SecurityScanRun | None, DependencyRun | None]:
        # DependencyService is backed by the request-scoped SQLAlchemy session.
        # Keep it on the request thread and give the independent security service
        # (which owns its own session) the worker thread.
        with ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="pipeline-security"
        ) as executor:
            security_future = executor.submit(
                self._security_scan_service.run,
                project_id,
                resume_failed=resume_security,
            )
            dependency_run = self._dependency_service.run(project_id)
            security_run = security_future.result()
        return security_run, dependency_run
