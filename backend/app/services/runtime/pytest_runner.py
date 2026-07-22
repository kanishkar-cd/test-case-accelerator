from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PytestRunResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: float
    junit_path: Path
    timed_out: bool = False


class PytestRunner:
    def run(self, test_file: Path, *, timeout_seconds: int) -> PytestRunResult:
        junit_path = test_file.parent / "runtime-results.xml"
        command = [
            sys.executable, "-m", "pytest", str(test_file.name), "-q",
            f"--junitxml={junit_path}",
        ]
        environment = {
            key: value for key, value in os.environ.items()
            if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PYTHONPATH"}
        }
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                command,
                cwd=test_file.parent,
                env=environment,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return PytestRunResult(
                completed.returncode,
                completed.stdout[-100_000:],
                completed.stderr[-100_000:],
                (time.perf_counter() - started) * 1000,
                junit_path,
            )
        except subprocess.TimeoutExpired as error:
            return PytestRunResult(
                124,
                (error.stdout or "")[-100_000:] if isinstance(error.stdout, str) else "",
                (error.stderr or "")[-100_000:] if isinstance(error.stderr, str) else "",
                (time.perf_counter() - started) * 1000,
                junit_path,
                timed_out=True,
            )
