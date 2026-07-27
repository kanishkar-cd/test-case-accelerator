from __future__ import annotations

import json
import logging
import subprocess
import time
import uuid
from collections import Counter
from pathlib import Path

from app.database.models.security_scan import SecurityScanRun
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.security_scan_repository import SecurityScanRepository
from app.services.ingestion.storage_service import StorageService

logger = logging.getLogger(__name__)

DEFAULT_EXCLUDES = (
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
)


class SecurityScanError(RuntimeError):
    """Raised when Semgrep cannot produce a valid JSON scan result."""


class SemgrepRunner:
    def __init__(
        self,
        executable: str = "semgrep",
        config: str = "auto",
        timeout_seconds: int = 300,
    ) -> None:
        self.executable = executable
        self.config = config
        self.timeout_seconds = timeout_seconds

    def scan(self, source_directory: Path) -> dict:
        source_directory = source_directory.resolve()
        if not source_directory.is_dir():
            raise SecurityScanError(
                f"Project source directory does not exist: {source_directory}"
            )
        command = [
            self.executable,
            "scan",
            "--json",
            "--no-git-ignore",
            *(
                argument
                for pattern in DEFAULT_EXCLUDES
                for argument in ("--exclude", pattern)
            ),
            "--config",
            self.config,
            str(source_directory),
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SecurityScanError(f"Semgrep execution failed: {error}") from error
        try:
            payload = json.loads(completed.stdout)
        except (json.JSONDecodeError, TypeError) as error:
            raise SecurityScanError("Semgrep did not return valid JSON output") from error
        if completed.returncode not in (0, 1):
            errors = payload.get("errors") or []
            first_error = errors[0] if errors else None
            detail = (
                first_error.get("message")
                if isinstance(first_error, dict)
                else str(first_error or "")
            )
            if not detail:
                detail = (completed.stderr or "").strip()[:2_000]
            if not detail:
                detail = "unknown Semgrep error"
            raise SecurityScanError(f"Semgrep scan failed: {detail}")
        return payload


class SecurityScanService:
    def __init__(
        self,
        project_repository: ProjectRepository,
        repository: SecurityScanRepository,
        storage_service: StorageService,
        runner: SemgrepRunner,
    ) -> None:
        self._project_repository = project_repository
        self._repository = repository
        self._storage_service = storage_service
        self._runner = runner

    def run(
        self, project_id: uuid.UUID, *, resume_failed: bool = False
    ) -> SecurityScanRun | None:
        project = self._project_repository.get_by_id(project_id)
        if project is None:
            return None
        previous = self._repository.get_latest_by_project_id(project_id)
        if previous is not None and previous.status == "completed":
            return previous
        if resume_failed and previous is not None and previous.status == "failed":
            run = previous
            self._repository.prepare_retry(run)
        else:
            run = self._repository.create(project_id)
        started = time.monotonic()
        logger.info(
            "Security scan started project_id=%s run_id=%s retry_count=%s",
            project_id,
            run.id,
            run.retry_count,
        )
        try:
            project_directory = self._storage_service.resolve_project_directory(
                project.id, project.storage_path
            )
            source_directory = (project_directory / "source").resolve()
            payload = self._runner.scan(source_directory)
            findings = self._findings(payload, source_directory)
            duration_ms = round((time.monotonic() - started) * 1000)
            self._repository.complete(
                run,
                findings,
                self._summary(payload, findings, duration_ms=duration_ms),
            )
            logger.info(
                "Security scan completed project_id=%s run_id=%s findings=%s duration_ms=%s",
                project_id,
                run.id,
                len(findings),
                duration_ms,
            )
        except Exception as error:
            self._repository.fail(run, str(error))
            logger.exception(
                "Security scan failed project_id=%s run_id=%s duration_ms=%s",
                project_id,
                run.id,
                round((time.monotonic() - started) * 1000),
            )
            raise
        return run

    def retry(self, run_id: uuid.UUID) -> SecurityScanRun:
        run = self._repository.get_by_id(run_id)
        if run is None:
            raise SecurityScanError("Security scan run not found")
        if run.status != "failed":
            raise SecurityScanError("Only failed security scans can be retried")
        result = self.run(run.project_id, resume_failed=True)
        assert result is not None
        return result

    def get_run(self, run_id: uuid.UUID) -> SecurityScanRun | None:
        return self._repository.get_by_id(run_id)

    def get_latest_run(self, project_id: uuid.UUID) -> SecurityScanRun | None:
        return self._repository.get_latest_by_project_id(project_id)

    @staticmethod
    def _values(value: object) -> list[str]:
        if value is None:
            return []
        return [str(item) for item in value] if isinstance(value, list) else [str(value)]

    def _findings(self, payload: dict, source_directory: Path) -> list[dict]:
        findings = []
        for result in payload.get("results", []):
            if not isinstance(result, dict):
                continue
            extra = result.get("extra") or {}
            metadata = extra.get("metadata") or {}
            raw_path = Path(result.get("path", ""))
            resolved_path = (
                raw_path.resolve()
                if raw_path.is_absolute()
                else (source_directory / raw_path).resolve()
            )
            try:
                file = str(resolved_path.relative_to(source_directory.resolve()))
            except ValueError:
                file = str(raw_path)
            findings.append(
                {
                    "rule_id": str(result.get("check_id", "unknown")),
                    "severity": str(extra.get("severity", "UNKNOWN")).upper(),
                    "cwe": self._values(metadata.get("cwe")),
                    "owasp": self._values(metadata.get("owasp")),
                    "file": file.replace("\\", "/"),
                    "line": int((result.get("start") or {}).get("line") or 1),
                    "message": str(extra.get("message", "")),
                    "metadata": metadata,
                }
            )
        return findings

    @staticmethod
    def _summary(
        payload: dict, findings: list[dict], *, duration_ms: int | None = None
    ) -> dict:
        scanned = (payload.get("paths") or {}).get("scanned") or []
        scanned_files = {
            str(path).replace("\\", "/")
            for path in scanned
            if isinstance(path, (str, Path)) and str(path)
        }
        if not scanned_files:
            scanned_files = {
                str(result.get("path")).replace("\\", "/")
                for result in payload.get("results", [])
                if isinstance(result, dict) and result.get("path")
            }
        return {
            "total_findings": len(findings),
            "by_severity": dict(Counter(item["severity"] for item in findings)),
            "files_scanned": len(scanned_files),
            "errors": len(payload.get("errors") or []),
            "engine": "semgrep",
            "duration_ms": duration_ms,
        }
