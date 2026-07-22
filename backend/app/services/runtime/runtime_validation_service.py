from __future__ import annotations

import uuid

from app.database.models.runtime_validation import RuntimeValidationRun
from app.database.repositories.code_understanding_repository import CodeUnderstandingRepository
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.runtime_validation_repository import RuntimeValidationRepository
from app.schemas.runtime_validation import RuntimeValidationReport
from app.schemas.test_case import TestCase
from app.services.ingestion.storage_service import StorageService
from app.services.runtime.execution_manager import ExecutionManager


class RuntimeValidationError(RuntimeError):
    pass


class RuntimeProjectNotFoundError(RuntimeValidationError):
    pass


class RuntimeSourceRunNotFoundError(RuntimeValidationError):
    pass


class RuntimeArtifactNotReadyError(RuntimeValidationError):
    pass


class RuntimeValidationRunNotFoundError(RuntimeValidationError):
    pass


class RuntimeValidationService:
    def __init__(
        self,
        project_repository: ProjectRepository,
        code_repository: CodeUnderstandingRepository,
        runtime_repository: RuntimeValidationRepository,
        storage_service: StorageService,
        execution_manager: ExecutionManager,
    ) -> None:
        self._projects = project_repository
        self._code_runs = code_repository
        self._runtime_runs = runtime_repository
        self._storage = storage_service
        self._execution = execution_manager

    def run(
        self, *, project_id: uuid.UUID,
        code_understanding_run_id: uuid.UUID | None,
        base_url: str, test_case_ids: list[str] | None,
        timeout_seconds: int,
    ) -> RuntimeValidationRun:
        project = self._projects.get_by_id(project_id)
        if project is None:
            raise RuntimeProjectNotFoundError("Project not found")
        source_run = (
            self._code_runs.get_by_id(code_understanding_run_id)
            if code_understanding_run_id is not None
            else self._code_runs.get_latest_completed_by_project_id(project_id)
        )
        if source_run is None or source_run.project_id != project_id:
            raise RuntimeSourceRunNotFoundError("Stage 6 source run not found")
        if source_run.status != "completed":
            raise RuntimeArtifactNotReadyError("Stage 6 source run is not completed")
        optimization = (source_run.result or {}).get("quality_optimization")
        suite = optimization.get("optimized_test_suite") if isinstance(optimization, dict) else None
        if not isinstance(suite, list):
            raise RuntimeArtifactNotReadyError(
                "A completed Stage 6 optimized test suite is required"
            )
        test_cases = [TestCase.model_validate(item) for item in suite]
        if test_case_ids is not None:
            requested = set(test_case_ids)
            test_cases = [case for case in test_cases if case.id in requested]
            missing = requested - {case.id for case in test_cases}
            if missing:
                raise RuntimeArtifactNotReadyError(
                    f"Unknown test case IDs: {', '.join(sorted(missing))}"
                )
        run = self._runtime_runs.create_run(
            project_id=project_id,
            source_stage_run_id=source_run.id,
            base_url=base_url,
        )
        try:
            self._runtime_runs.mark_running(run)
            project_directory = self._storage.resolve_project_directory(
                project_id, project.storage_path
            )
            outcome = self._execution.execute(
                source_directory=project_directory / "source",
                test_cases=test_cases,
                base_url=base_url,
                timeout_seconds=timeout_seconds,
            )
            self._runtime_runs.complete(
                run,
                results=outcome.results,
                summary=outcome.summary,
                duration_ms=outcome.duration_ms,
            )
            return run
        except Exception as error:
            self._runtime_runs.fail(run, str(error))
            raise

    def get_run(self, run_id: uuid.UUID) -> RuntimeValidationRun:
        run = self._runtime_runs.get_by_id(run_id)
        if run is None:
            raise RuntimeValidationRunNotFoundError("Runtime validation run not found")
        return run

    def get_report(self, run_id: uuid.UUID) -> RuntimeValidationReport:
        run = self.get_run(run_id)
        if run.summary is None:
            raise RuntimeArtifactNotReadyError("Runtime report is not available")
        results = [
            {
                "test_case_id": item.test_case_id,
                "runtime_status": item.runtime_status,
                "expected_result": item.expected_result,
                "actual_result": item.actual_result,
                "assertion_failure": item.assertion_failure,
                "logs": item.logs,
                "execution_time_ms": item.execution_time_ms,
            }
            for item in run.results
        ]
        return RuntimeValidationReport(
            run_id=run.id,
            project_id=run.project_id,
            source_stage_run_id=run.source_stage_run_id,
            status=run.status,
            summary=run.summary,
            pass_rate=float(run.summary.get("pass_rate", 0)),
            duration_ms=float(run.duration_ms or 0),
            failed_tests=[item["test_case_id"] for item in results if item["runtime_status"] == "Failed"],
            skipped_tests=[item["test_case_id"] for item in results if item["runtime_status"] in {"Skipped", "NotExecutable"}],
            results=results,
        )
