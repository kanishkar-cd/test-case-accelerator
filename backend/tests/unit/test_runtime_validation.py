import uuid
from pathlib import Path
from unittest.mock import Mock

from app.database.models.runtime_validation import RuntimeValidationStatus
from app.schemas.test_case import TestCase as Case
from app.services.runtime.execution_manager import ExecutionManager
from app.services.runtime.pytest_runner import PytestRunResult, PytestRunner
from app.services.runtime.report_generator import ReportGenerator
from app.services.runtime.result_collector import ResultCollector
from app.services.runtime.runtime_validation_service import RuntimeValidationService
from app.services.runtime.test_file_builder import (
    ExecutableTest,
    TestBuildResult as BuildResult,
    TestFileBuilder,
)


def _case(case_id="TC-1", **trace):
    return Case.model_validate({
        "id": case_id,
        "title": "Get health",
        "description": "Check health endpoint",
        "category": "positive",
        "priority": "medium",
        "severity": "minor",
        "steps": ["GET /health"],
        "expected_results": ["HTTP 200"],
        "traceability": {"route": "/health", "method": "GET", "expected_status": 200, **trace},
    })


def test_file_builder_compiles_http_and_marks_missing_runtime_data(tmp_path) -> None:
    result = TestFileBuilder().build(
        [_case(), _case("TC-2", route=None, method=None)],
        workspace=tmp_path,
        base_url="http://127.0.0.1:9999",
    )

    assert result.test_file is not None
    assert "def test_tc_1" in result.test_file.read_text(encoding="utf-8")
    assert result.executable[0].url == "http://127.0.0.1:9999/health"
    assert result.not_executable[0]["runtime_status"] == "NotExecutable"
    assert "route" in result.not_executable[0]["assertion_failure"]


def test_pytest_runner_captures_machine_readable_result(tmp_path) -> None:
    test_file = tmp_path / "test_runtime_generated.py"
    test_file.write_text("def test_passes():\n    assert True\n", encoding="utf-8")

    result = PytestRunner().run(test_file, timeout_seconds=30)

    assert result.exit_code == 0
    assert result.junit_path.is_file()
    assert result.duration_ms > 0


def test_result_collector_parses_failure_and_actual_response(tmp_path) -> None:
    junit = tmp_path / "result.xml"
    junit.write_text(
        '<testsuite><testcase name="test_tc_1" time="0.125">'
        '<failure message="status mismatch">details</failure>'
        '</testcase></testsuite>',
        encoding="utf-8",
    )
    sidecars = tmp_path / "runtime-results"
    sidecars.mkdir()
    (sidecars / "test_tc_1.json").write_text(
        '{"actual_result":{"status_code":500},"execution_time_ms":100}',
        encoding="utf-8",
    )
    run = PytestRunResult(1, "stdout", "stderr", 130, junit)
    executable = [ExecutableTest(
        "TC-1", "test_tc_1", "test_tc_1", "GET", "http://example/health",
        {"status_code": 200, "body": None},
    )]

    result = ResultCollector().collect(run, executable, sidecars)[0]

    assert result["runtime_status"] == "Failed"
    assert result["actual_result"] == {"status_code": 500}
    assert "details" in result["assertion_failure"]
    assert result["execution_time_ms"] == 125


def test_execution_manager_coordinates_builder_runner_collector_and_cleanup(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    builder, runner, collector = Mock(), Mock(), Mock()
    executable = [ExecutableTest(
        "TC-1", "test_tc_1", "test_tc_1", "GET", "http://example/health",
        {"status_code": 200},
    )]
    test_file = tmp_path / "placeholder.py"
    builder.build.return_value = BuildResult(test_file, executable, [], tmp_path)
    pytest_result = Mock()
    runner.run.return_value = pytest_result
    collector.collect.return_value = [{
        "test_case_id": "TC-1", "runtime_status": "Passed",
        "expected_result": {}, "actual_result": {}, "assertion_failure": None,
        "logs": None, "execution_time_ms": 1,
    }]
    manager = ExecutionManager(builder, runner, collector, ReportGenerator())

    outcome = manager.execute(
        source_directory=source, test_cases=[_case()],
        base_url="http://example", timeout_seconds=10,
    )

    assert outcome.summary["passed"] == 1
    builder.build.assert_called_once()
    runner.run.assert_called_once()
    collector.collect.assert_called_once()


def test_runtime_validation_service_loads_stage_six_and_persists_results(tmp_path) -> None:
    project_id, source_run_id = uuid.uuid4(), uuid.uuid4()
    source = tmp_path / "project" / "source"
    source.mkdir(parents=True)
    project = Mock(id=project_id, storage_path=str(tmp_path / "project"))
    source_run = Mock(
        id=source_run_id,
        project_id=project_id,
        status="completed",
        result={"quality_optimization": {"optimized_test_suite": [_case().model_dump(mode="json")]}},
    )
    projects, code_runs, runtime_runs, storage, execution = (
        Mock(), Mock(), Mock(), Mock(), Mock()
    )
    projects.get_by_id.return_value = project
    code_runs.get_by_id.return_value = source_run
    run = Mock(id=uuid.uuid4(), status=RuntimeValidationStatus.PENDING)
    runtime_runs.create_run.return_value = run
    storage.resolve_project_directory.return_value = tmp_path / "project"
    execution.execute.return_value = Mock(
        results=[{"test_case_id": "TC-1", "runtime_status": "Passed"}],
        summary={"passed": 1, "failed": 0, "skipped": 0, "not_executable": 0, "total": 1, "pass_rate": 100},
        duration_ms=10,
    )
    service = RuntimeValidationService(
        projects, code_runs, runtime_runs, storage, execution
    )

    result = service.run(
        project_id=project_id,
        code_understanding_run_id=source_run_id,
        base_url="http://127.0.0.1:8000",
        test_case_ids=None,
        timeout_seconds=30,
    )

    assert result is run
    runtime_runs.mark_running.assert_called_once_with(run)
    runtime_runs.complete.assert_called_once()
    execution.execute.assert_called_once()


def test_report_generator_counts_all_runtime_outcomes() -> None:
    summary = ReportGenerator.summary([
        {"runtime_status": "Passed"},
        {"runtime_status": "Failed"},
        {"runtime_status": "Skipped"},
        {"runtime_status": "NotExecutable"},
    ])
    assert summary == {
        "passed": 1, "failed": 1, "skipped": 1, "not_executable": 1,
        "total": 4, "pass_rate": 25.0,
    }
