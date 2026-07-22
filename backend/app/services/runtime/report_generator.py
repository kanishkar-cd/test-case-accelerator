from __future__ import annotations

from typing import Any


class ReportGenerator:
    @staticmethod
    def summary(results: list[dict[str, Any]]) -> dict[str, Any]:
        counts = {"passed": 0, "failed": 0, "skipped": 0, "not_executable": 0}
        mapping = {
            "Passed": "passed", "Failed": "failed", "Skipped": "skipped",
            "NotExecutable": "not_executable",
        }
        for result in results:
            counts[mapping[result["runtime_status"]]] += 1
        total = len(results)
        counts["total"] = total
        counts["pass_rate"] = round(counts["passed"] / total * 100, 2) if total else 0.0
        return counts
