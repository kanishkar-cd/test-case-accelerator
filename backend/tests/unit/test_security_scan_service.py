import uuid
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.services.security_scan.security_scan_service import (
    SecurityScanError,
    SecurityScanService,
    SemgrepRunner,
)


def test_security_scan_persists_normalized_semgrep_json_findings() -> None:
    project_id = uuid.uuid4()
    project = Mock(id=project_id, storage_path="projects/example")
    run = Mock(status="running")
    repository = Mock()
    repository.get_latest_by_project_id.return_value = None
    repository.create.return_value = run
    storage = Mock()
    storage.resolve_project_directory.return_value = Path("/tmp/project")
    runner = Mock()
    runner.scan.return_value = {
        "results": [{
            "check_id": "python.lang.security.audit.eval-detected",
            "path": "/tmp/project/source/app.py",
            "start": {"line": 12},
            "extra": {
                "severity": "ERROR",
                "message": "Avoid eval",
                "metadata": {"cwe": ["CWE-95"], "owasp": ["A03:2021"]},
            },
        }],
        "paths": {"scanned": ["app.py"]},
        "errors": [],
    }
    service = SecurityScanService(
        Mock(get_by_id=Mock(return_value=project)), repository, storage, runner
    )

    assert service.run(project_id) is run
    runner.scan.assert_called_once_with(Path("/tmp/project/source").resolve())
    findings = repository.complete.call_args.args[1]
    summary = repository.complete.call_args.args[2]
    assert findings[0] == {
        "rule_id": "python.lang.security.audit.eval-detected",
        "severity": "ERROR",
        "cwe": ["CWE-95"],
        "owasp": ["A03:2021"],
        "file": "app.py",
        "line": 12,
        "message": "Avoid eval",
        "metadata": {"cwe": ["CWE-95"], "owasp": ["A03:2021"]},
    }
    assert summary["total_findings"] == 1
    assert summary["by_severity"] == {"ERROR": 1}
    assert isinstance(summary["duration_ms"], int)


def test_semgrep_runner_rejects_non_json_output(monkeypatch) -> None:
    source_directory = Path(".").resolve()
    run = Mock(return_value=Mock(stdout="plain text", stderr="", returncode=2))
    monkeypatch.setattr(
        "subprocess.run",
        run,
    )
    with pytest.raises(SecurityScanError, match="valid JSON"):
        SemgrepRunner().scan(source_directory)

    command = run.call_args.args[0]
    assert "--no-git-ignore" in command
    assert command[-1] == str(source_directory)
    assert run.call_args.kwargs["encoding"] == "utf-8"
    assert run.call_args.kwargs["errors"] == "replace"


def test_semgrep_runner_captures_unicode_stderr_safely(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "subprocess.run",
        Mock(
            return_value=Mock(
                stdout='{"results": [], "errors": [], "paths": {"scanned": []}}',
                stderr="scanner warning: café \ufffd",
                returncode=2,
            )
        ),
    )

    with pytest.raises(SecurityScanError, match="café"):
        SemgrepRunner().scan(Path("."))


def test_summary_deduplicates_scanned_paths_and_counts_severities() -> None:
    payload = {
        "paths": {"scanned": ["src/app.py", "src/app.py", "src/utils.py"]},
        "results": [],
        "errors": [{"message": "one parse warning"}],
    }
    findings = [
        {"severity": "ERROR"},
        {"severity": "ERROR"},
        {"severity": "WARNING"},
    ]

    summary = SecurityScanService._summary(payload, findings)

    assert summary["files_scanned"] == 2
    assert summary["total_findings"] == 3
    assert summary["by_severity"] == {"ERROR": 2, "WARNING": 1}
    assert summary["errors"] == 1


def test_summary_uses_finding_paths_when_semgrep_omits_paths() -> None:
    payload = {
        "results": [
            {"path": "src/app.py"},
            {"path": "src/app.py"},
            {"path": "src/utils.py"},
        ],
        "errors": [],
    }

    summary = SecurityScanService._summary(payload, [])

    assert summary["files_scanned"] == 2


def test_completed_security_scan_is_reused_on_resume() -> None:
    completed = Mock(status="completed")
    repository = Mock()
    repository.get_latest_by_project_id.return_value = completed
    service = SecurityScanService(Mock(), repository, Mock(), Mock())

    assert service.run(uuid.uuid4(), resume_failed=True) is completed
    repository.create.assert_not_called()
