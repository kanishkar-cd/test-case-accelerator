import io
import uuid
import zipfile
from datetime import UTC, datetime
from unittest.mock import Mock

from app.database.models.runtime_validation import RuntimeValidationStatus
from app.dependencies.project import get_upload_service
from app.dependencies.runtime_validation import get_runtime_validation_service
from app.main import app
from app.schemas.runtime_validation import RuntimeValidationReport


def _zip() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("main.py", "from fastapi import FastAPI\napp = FastAPI()")
    return output.getvalue()


def test_upload_then_runtime_validation_persists_and_reports(client, project_factory) -> None:
    project = project_factory()
    upload = Mock()
    upload.upload_project.return_value = project
    app.dependency_overrides[get_upload_service] = lambda: upload
    uploaded = client.post(
        "/projects/upload",
        data={"name": "Runtime sample"},
        files={"uploaded_file": ("sample.zip", _zip(), "application/zip")},
    )
    assert uploaded.status_code == 201

    now = datetime.now(UTC)
    run_id, source_id = uuid.uuid4(), uuid.uuid4()
    run = Mock(
        id=run_id, project_id=project.id, source_stage_run_id=source_id,
        status=RuntimeValidationStatus.COMPLETED, execution_mode="managed",
        base_url="http://127.0.0.1:8000", duration_ms=12.5,
        summary={"passed": 1, "failed": 0, "skipped": 0, "not_executable": 0, "total": 1, "pass_rate": 100},
        error_message=None, created_at=now, started_at=now, finished_at=now,
    )
    report = RuntimeValidationReport(
        run_id=run_id, project_id=project.id, source_stage_run_id=source_id,
        status="completed", summary=run.summary, pass_rate=100,
        duration_ms=12.5, failed_tests=[], skipped_tests=[], results=[{
            "test_case_id": "TC-1", "runtime_status": "Passed",
            "expected_result": {"status_code": 200},
            "actual_result": {"status_code": 200}, "execution_time_ms": 5,
        }],
    )
    service = Mock()
    service.run.return_value = run
    service.get_run.return_value = run
    service.get_report.return_value = report
    app.dependency_overrides[get_runtime_validation_service] = lambda: service

    created = client.post(
        f"/projects/{project.id}/runtime-validation",
        json={"code_understanding_run_id": str(source_id), "base_url": "http://127.0.0.1:8000"},
    )
    fetched = client.get(f"/runtime-validations/{run_id}")
    reported = client.get(f"/runtime-validations/{run_id}/report")

    assert created.status_code == 201
    assert fetched.json()["status"] == "completed"
    assert reported.status_code == 200
    assert reported.json()["results"][0]["runtime_status"] == "Passed"
    service.run.assert_called_once()
    service.get_report.assert_called_once_with(run_id)
