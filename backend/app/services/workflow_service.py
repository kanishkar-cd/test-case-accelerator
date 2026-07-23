"""Application-level orchestration for the complete Stage 1-5 workflow."""

from dataclasses import dataclass

from app.database.models.code_understanding import CodeUnderstandingRun
from app.database.models.dependency import DependencyRun
from app.database.models.project import Project
from app.services.code_understanding.code_understanding_service import (
    CodeUnderstandingService,
)
from app.services.dependency.dependency_service import DependencyService


class WorkflowError(RuntimeError):
    """Raised when a workflow stage does not produce its required artifact."""


@dataclass(frozen=True)
class WorkflowResult:
    project: Project
    dependency_run: DependencyRun
    code_understanding_run: CodeUnderstandingRun


class WorkflowService:
    """Continue an ingested Stage 1 project through Stages 2-5."""

    def __init__(
        self,
        dependency_service: DependencyService,
        code_understanding_service: CodeUnderstandingService,
    ) -> None:
        self._dependency_service = dependency_service
        self._code_understanding_service = code_understanding_service

    def run(self, project: Project) -> WorkflowResult:
        dependency_run = self._dependency_service.run(project.id)
        if dependency_run is None:
            raise WorkflowError("Project was not available for dependency discovery")
        code_understanding_run = self._code_understanding_service.run(
            project.id, dependency_run.id
        )
        return WorkflowResult(
            project=project,
            dependency_run=dependency_run,
            code_understanding_run=code_understanding_run,
        )

    def resume(self, project: Project) -> WorkflowResult:
        import logging
        logger = logging.getLogger(__name__)
        logger.info("Pipeline resumed.")
        logger.info("Skipping completed Stage 1.")
        
        state = self._code_understanding_service.get_latest_pipeline_state(project.id)
        dependency_run = state.get("dependency_run")
        
        if dependency_run is not None and dependency_run.status == "completed":
            logger.info("Skipping completed Stage 2.")
        else:
            logger.info("Resuming from Stage 2.")
            dependency_run = self._dependency_service.run(project.id)
            if dependency_run is None:
                raise WorkflowError("Project was not available for dependency discovery")
        
        code_understanding_run = self._code_understanding_service.run(
            project.id, dependency_run.id
        )
        return WorkflowResult(
            project=project,
            dependency_run=dependency_run,
            code_understanding_run=code_understanding_run,
        )
