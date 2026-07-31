from __future__ import annotations

import logging
import re
import uuid

from app.database.models.runtime_validation import RuntimeValidationRun
from app.database.models.code_understanding import CodeUnderstandingStatus
from app.database.repositories.code_understanding_repository import CodeUnderstandingRepository
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.runtime_validation_repository import RuntimeValidationRepository
from app.schemas.runtime_validation import RuntimeValidationReport
from app.schemas.runtime_preparation import (
    RuntimeExecutionPlan,
    RuntimeExecutionTarget,
    RuntimePreparationIssue,
)
from app.schemas.test_case import TestCase
from app.services.ingestion.storage_service import StorageService
from app.services.runtime.execution_manager import ExecutionManager
from app.services.runtime.openapi_metadata_service import OpenAPIMetadataService
from app.services.runtime.sut_backend_manager import (
    SUT_BASE_URL,
    SUTBackendManager,
    SUTBackendStartupError,
)

logger = logging.getLogger(__name__)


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
        openapi_metadata_service: OpenAPIMetadataService | None = None,
        sut_backend_manager: SUTBackendManager | None = None,
    ) -> None:
        self._projects = project_repository
        self._code_runs = code_repository
        self._runtime_runs = runtime_repository
        self._storage = storage_service
        self._execution = execution_manager
        self._openapi = openapi_metadata_service or OpenAPIMetadataService()
        self._sut_backend = (
            sut_backend_manager or SUTBackendManager(self._openapi)
        )

    def run(
        self, *, project_id: uuid.UUID,
        code_understanding_run_id: uuid.UUID | None,
        base_url: str, test_case_ids: list[str] | None,
        timeout_seconds: int,
    ) -> RuntimeValidationRun:
        normalized_base_url = base_url.rstrip("/")
        if normalized_base_url != SUT_BASE_URL:
            raise RuntimeArtifactNotReadyError(
                f"Runtime Validation target is fixed at {SUT_BASE_URL}."
            )
        base_url = SUT_BASE_URL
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
        if source_run.status != "completed" and not (
            source_run.status == CodeUnderstandingStatus.RUNNING
            and source_run.failed_stage == "runtime_validation"
        ):
            raise RuntimeArtifactNotReadyError("Stage 6 source run is not completed")
        result = source_run.result or {}
        project_directory = self._storage.resolve_project_directory(
            project_id, project.storage_path
        )
        source_directory = project_directory / "source"
        logger.warning(
            "Runtime Validation SUT startup diagnostics: project_id=%s "
            "stored_project_path=%s resolved_project_root=%s "
            "resolved_source_directory=%s source_directory_exists=%s",
            project_id,
            project.storage_path,
            project_directory.resolve(),
            source_directory.resolve(),
            source_directory.is_dir(),
        )
        try:
            lease = self._sut_backend.ensure_running(
                source_directory,
                expected_endpoints=self._expected_endpoints(result),
                timeout_seconds=30,
            )
        except SUTBackendStartupError as error:
            raise RuntimeArtifactNotReadyError(str(error)) from error
        with lease:
            return self._run_against_backend(
                project_id=project_id,
                project_directory=project_directory,
                source_run=source_run,
                result=result,
                openapi_document=lease.document,
                sut_lease=lease,
                base_url=base_url,
                test_case_ids=test_case_ids,
                timeout_seconds=timeout_seconds,
            )

    @staticmethod
    def _expected_endpoints(result: dict) -> list[dict]:
        endpoints = result.get("api_endpoints", [])
        if isinstance(endpoints, list) and endpoints:
            return [
                item for item in endpoints if isinstance(item, dict)
            ]
        plan = result.get("runtime_execution_plan", {})
        targets = plan.get("targets", []) if isinstance(plan, dict) else []
        return [
            {
                "route": target.get("route"),
                "method": target.get("http_method"),
            }
            for target in targets
            if isinstance(target, dict)
            and target.get("route")
            and target.get("http_method")
        ]

    def _run_against_backend(
        self,
        *,
        project_id: uuid.UUID,
        project_directory,
        source_run,
        result: dict,
        openapi_document: dict,
        sut_lease,
        base_url: str,
        test_case_ids: list[str] | None,
        timeout_seconds: int,
    ) -> RuntimeValidationRun:
        plan_payload = result.get("runtime_execution_plan")
        preparation_failures: list[dict] = []
        if plan_payload is not None:
            plan = RuntimeExecutionPlan.model_validate(plan_payload)
            completed_targets, openapi_error = self._openapi.complete(
                plan.targets,
                base_url=SUT_BASE_URL,
                timeout_seconds=timeout_seconds,
                document=openapi_document,
            )
            if openapi_error:
                completed_targets = [
                    self._backend_unavailable(target, openapi_error)
                    for target in completed_targets
                ]
            plan = plan.model_copy(update={"targets": completed_targets})
            test_cases, preparation_failures = self._from_runtime_plan(plan)
            available_ids = {target.test_case_id for target in plan.targets}
        else:
            optimization = result.get("quality_optimization")
            suite = (
                optimization.get("optimized_test_suite")
                if isinstance(optimization, dict) else None
            )
            if not isinstance(suite, list):
                raise RuntimeArtifactNotReadyError(
                    "A runtime execution plan or completed Stage 6 optimized "
                    "test suite is required"
                )
            test_cases = [TestCase.model_validate(item) for item in suite]
            available_ids = {case.id for case in test_cases}
        if test_case_ids is not None:
            requested = set(test_case_ids)
            missing = requested - available_ids
            if missing:
                raise RuntimeArtifactNotReadyError(
                    f"Unknown test case IDs: {', '.join(sorted(missing))}"
                )
            if plan_payload is not None:
                requested = self._include_runtime_prerequisites(
                    test_cases, requested
                )
            test_cases = [
                case for case in test_cases
                if self._test_case_id(case) in requested
            ]
            preparation_failures = [
                item for item in preparation_failures
                if item["test_case_id"] in requested
            ]
        run = self._runtime_runs.create_run(
            project_id=project_id,
            source_stage_run_id=source_run.id,
            base_url=base_url,
        )
        try:
            self._runtime_runs.mark_running(run)
            outcome = self._execution.execute(
                source_directory=project_directory / "source",
                test_cases=test_cases,
                base_url=base_url,
                timeout_seconds=timeout_seconds,
                preparation_failures=preparation_failures,
            )
            has_http_500 = any(
                self._status_code(item.get("actual_result")) == 500
                for item in outcome.results
            )
            sut_output = sut_lease.captured_output(
                wait_for_diagnostics=has_http_500
            )
            results = self._attach_sut_tracebacks(outcome.results, sut_output)
            self._runtime_runs.complete(
                run,
                results=results,
                summary=outcome.summary,
                duration_ms=outcome.duration_ms,
            )
            return run
        except Exception as error:
            self._runtime_runs.fail(run, str(error))
            self._code_runs.fail(
                source_run, str(error), failed_stage="runtime_validation"
            )
            raise

    @classmethod
    def _attach_sut_tracebacks(
        cls, results: list[dict], sut_output: list[str]
    ) -> list[dict]:
        """Attach captured SUT diagnostics only to HTTP 500 results."""
        failed = [
            result for result in results
            if cls._status_code(result.get("actual_result")) == 500
        ]
        if not failed:
            return results

        traceback = cls._extract_sut_traceback(sut_output)
        for result in failed:
            test_case_id = result.get("test_case_id", "unknown")
            logger.error(
                "Runtime HTTP 500: test_case_id=%s\nSUT traceback:\n%s",
                test_case_id,
                traceback or "(no traceback captured from SUT stdout/stderr)",
            )
            if not traceback:
                continue
            existing_logs = result.get("logs")
            diagnostic = f"SUT traceback:\n{traceback}"
            result["logs"] = (
                f"{existing_logs.rstrip()}\n\n{diagnostic}"
                if isinstance(existing_logs, str) and existing_logs.strip()
                else diagnostic
            )
            existing_failure = result.get("assertion_failure")
            result["assertion_failure"] = (
                f"{existing_failure.rstrip()}\n\n{diagnostic}"
                if isinstance(existing_failure, str) and existing_failure.strip()
                else diagnostic
            )
        return results

    @staticmethod
    def _status_code(actual_result) -> int | None:
        if not isinstance(actual_result, dict):
            return None
        try:
            return int(actual_result.get("status_code"))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _extract_sut_traceback(output: list[str]) -> str | None:
        """Return traceback-bearing output while excluding normal startup noise."""
        markers = (
            "exception in asgi application",
            "traceback (most recent call last):",
        )
        start = next(
            (
                index for index, line in enumerate(output)
                if any(marker in line.casefold() for marker in markers)
            ),
            None,
        )
        if start is None:
            return None
        traceback = "\n".join(output[start:]).strip()
        return traceback or None

    def retry_pipeline(
        self, source_run_id: uuid.UUID, *, timeout_seconds: int = 120
    ) -> RuntimeValidationRun:
        """Retry Stage 7 using its previous immutable inputs."""
        source_run = self._code_runs.get_by_id(source_run_id)
        if (
            source_run is None
            or source_run.status != CodeUnderstandingStatus.FAILED
            or source_run.failed_stage != "runtime_validation"
        ):
            raise RuntimeArtifactNotReadyError(
                "Runtime Validation is not the failed pipeline stage"
            )
        previous = self._runtime_runs.get_latest_by_source_run_id(source_run_id)
        if previous is None or previous.status != "failed":
            raise RuntimeArtifactNotReadyError(
                "Failed Runtime Validation run not found"
            )
        self._code_runs.prepare_retry(source_run)
        try:
            retried = self.run(
                project_id=source_run.project_id,
                code_understanding_run_id=source_run.id,
                base_url=SUT_BASE_URL,
                test_case_ids=None,
                timeout_seconds=timeout_seconds,
            )
            self._code_runs.complete(source_run, dict(source_run.result or {}))
            return retried
        except Exception:
            # run() records both Runtime Validation and pipeline failure state.
            raise

    @staticmethod
    def _test_case_id(case: TestCase | RuntimeExecutionTarget) -> str:
        return case.id if isinstance(case, TestCase) else case.test_case_id

    @staticmethod
    def _from_runtime_plan(
        plan: RuntimeExecutionPlan,
    ) -> tuple[list[RuntimeExecutionTarget], list[dict]]:
        global_issues: dict[str, list] = {}
        for issue in plan.issues:
            global_issues.setdefault(issue.test_case_id, []).append(issue)

        executable: list[RuntimeExecutionTarget] = []
        failures: list[dict] = []
        for target in plan.targets:
            issues = (
                target.issues
                if target.executable or target.issues
                else global_issues.get(target.test_case_id, [])
            )
            if target.executable and not issues:
                executable.append(target)
                continue
            reasons = [
                {
                    "code": issue.code,
                    "message": issue.message,
                }
                for issue in issues
            ]
            if not reasons:
                reasons = [{
                    "code": "not_executable",
                    "message": "Runtime Preparation marked the test non-executable",
                }]
            failures.append({
                "test_case_id": target.test_case_id,
                "runtime_status": "Skipped",
                "expected_result": {
                    "source": "Runtime Preparation",
                    "classification": (
                        target.classification.value
                        if target.classification is not None else None
                    ),
                    "issues": reasons,
                },
                "actual_result": None,
                "assertion_failure": "; ".join(
                    reason["message"] for reason in reasons
                ),
                "logs": None,
                "execution_time_ms": 0.0,
            })
        return executable, failures

    @staticmethod
    def _backend_unavailable(
        target: RuntimeExecutionTarget, message: str
    ) -> RuntimeExecutionTarget:
        if target.executable and not target.issues:
            return target
        classification = target.classification
        if classification is not None and classification.value != "HTTP":
            return target
        updated = target.model_copy(deep=True)
        updated.executable = False
        updated.issues.append(RuntimePreparationIssue(
            test_case_id=updated.test_case_id,
            code="backend_unavailable",
            message=message,
        ))
        return updated

    @staticmethod
    def _include_runtime_prerequisites(
        targets: list[TestCase | RuntimeExecutionTarget],
        requested: set[str],
    ) -> set[str]:
        """Include POST creators needed by selected parameterized API tests."""
        runtime_targets = [
            target for target in targets
            if isinstance(target, RuntimeExecutionTarget)
        ]
        expanded = set(requested)
        changed = True
        while changed:
            changed = False
            selected = [
                target for target in runtime_targets
                if target.test_case_id in expanded and target.route
            ]
            for dependent in selected:
                for placeholder in re.findall(
                    r"\{([^{}:]+)(?::[^{}]+)?\}", dependent.route or ""
                ):
                    collection_route = (dependent.route or "").split(
                        "{" + placeholder, 1
                    )[0].rstrip("/")
                    creator = next(
                        (
                            target for target in runtime_targets
                            if target.test_case_id != dependent.test_case_id
                            and target.http_method == "POST"
                            and (target.route or "").rstrip("/")
                            == collection_route
                        ),
                        None,
                    )
                    if creator is not None and creator.test_case_id not in expanded:
                        expanded.add(creator.test_case_id)
                        changed = True
        return expanded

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
