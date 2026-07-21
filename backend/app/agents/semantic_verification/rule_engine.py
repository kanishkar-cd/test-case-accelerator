"""Deterministic verification of generated tests against Stage 3/source facts."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.schemas.test_case import TestCase
from app.schemas.test_verification import (
    TestCaseVerification,
    VerificationEvidence,
    VerificationFinding,
    VerificationStatus,
)


class VerificationRuleEngine:
    """Validate explicit test traceability without guessing missing targets."""

    def verify(
        self,
        test_cases: list[TestCase],
        stage3_payload: dict[str, Any],
        source_files: list[dict[str, Any]],
    ) -> list[TestCaseVerification]:
        duplicates = self._duplicate_ids(test_cases)
        return [
            self._verify_case(case, stage3_payload, source_files, case.id in duplicates)
            for case in test_cases
        ]

    @staticmethod
    def _duplicate_ids(test_cases: list[TestCase]) -> set[str]:
        ids = [case.id.casefold() for case in test_cases]
        titles = [" ".join(case.title.casefold().split()) for case in test_cases]
        steps = [
            tuple(" ".join(step.casefold().split()) for step in case.steps)
            for case in test_cases
        ]
        id_counts, title_counts, step_counts = map(Counter, (ids, titles, steps))
        return {
            case.id
            for case, case_id, title, case_steps in zip(
                test_cases, ids, titles, steps, strict=True
            )
            if (
                id_counts[case_id] > 1
                or title_counts[title] > 1
                or step_counts[case_steps] > 1
            )
        }

    def _verify_case(
        self,
        case: TestCase,
        stage3: dict[str, Any],
        source_files: list[dict[str, Any]],
        duplicate: bool,
    ) -> TestCaseVerification:
        findings: list[VerificationFinding] = []
        if duplicate:
            findings.append(
                self._finding(
                    "duplicate",
                    VerificationStatus.FAILED,
                    "Test case duplicates another case",
                )
            )
        if len(case.steps) != len(case.expected_results):
            findings.append(
                self._finding(
                    "test_structure",
                    VerificationStatus.FAILED,
                    "Each test step must have a corresponding expected result",
                )
            )

        trace = case.traceability or {}
        file_name = self._text(trace, "file", "path")
        symbol = self._text(trace, "symbol", "handler")
        route = self._text(trace, "route", "endpoint")
        method = self._text(trace, "method")

        if file_name:
            source = next(
                (item for item in source_files if item["path"] == file_name), None
            )
            if source is None:
                findings.append(
                    self._finding(
                        "file_exists",
                        VerificationStatus.FAILED,
                        f"Referenced file does not exist: {file_name}",
                    )
                )
            else:
                evidence = self._evidence(source, symbol, f"File exists: {file_name}")
                findings.append(
                    self._finding(
                        "file_exists",
                        VerificationStatus.VERIFIED,
                        "Referenced file exists",
                        [evidence],
                    )
                )
                if symbol:
                    symbols = set(source.get("functions", [])) | set(
                        source.get("classes", [])
                    )
                    status = (
                        VerificationStatus.VERIFIED
                        if symbol in symbols
                        else VerificationStatus.FAILED
                    )
                    detail = (
                        "Referenced symbol exists"
                        if symbol in symbols
                        else f"Referenced symbol does not exist: {symbol}"
                    )
                    findings.append(
                        self._finding(
                            "symbol_exists",
                            status,
                            detail,
                            [evidence] if symbol in symbols else [],
                        )
                    )

        if route:
            endpoint = next(
                (
                    item
                    for item in stage3.get("api_endpoints", [])
                    if item.get("route") == route
                    and (
                        not method
                        or item.get("method", "").casefold() == method.casefold()
                    )
                ),
                None,
            )
            if endpoint is None:
                findings.append(
                    self._finding(
                        "endpoint_exists",
                        VerificationStatus.FAILED,
                        f"Endpoint does not exist: {method or '*'} {route}",
                    )
                )
            else:
                evidence = self._endpoint_evidence(endpoint, source_files)
                findings.append(
                    self._finding(
                        "endpoint_exists",
                        VerificationStatus.VERIFIED,
                        "Endpoint and method exist",
                        [evidence],
                    )
                )
                self._check_endpoint_contract(trace, endpoint, evidence, findings)

        if not any((file_name, symbol, route)):
            findings.append(
                self._finding(
                    "traceability",
                    VerificationStatus.PARTIAL,
                    "No explicit file, symbol, or route was supplied for deterministic verification",
                )
            )

        status = self._overall_status(findings)
        confidence = {
            VerificationStatus.VERIFIED: 0.9,
            VerificationStatus.PARTIAL: 0.55,
            VerificationStatus.FAILED: 0.95,
        }[status]
        evidence = self._unique_evidence(findings)
        return TestCaseVerification(
            test_case_id=case.id,
            status=status,
            confidence=confidence,
            evidence=evidence,
            findings=findings,
        )

    def _check_endpoint_contract(self, trace, endpoint, evidence, findings) -> None:
        for trace_key, endpoint_key, label in (
            ("request_model", "request_type", "request_model"),
            ("response_model", "response_type", "response_model"),
        ):
            expected = trace.get(trace_key)
            if expected:
                actual = endpoint.get(endpoint_key)
                status = (
                    VerificationStatus.VERIFIED
                    if actual == expected
                    else VerificationStatus.FAILED
                )
                findings.append(
                    self._finding(
                        label,
                        status,
                        f"Expected {expected}; code-understanding reports {actual or 'none'}",
                        [evidence],
                    )
                )
        # Status codes, validations, and exception behavior are source-level claims;
        # retain them for the LLM when Stage 3 has no dedicated structured fields.

    @staticmethod
    def _text(value: dict[str, Any], *keys: str) -> str | None:
        for key in keys:
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                return item.strip()
        return None

    @staticmethod
    def _finding(check, status, detail, evidence=None) -> VerificationFinding:
        return VerificationFinding(
            check=check, status=status, detail=detail, evidence=evidence or []
        )

    @staticmethod
    def _evidence(source, symbol, detail) -> VerificationEvidence:
        content = source.get("content", "")
        line = None
        if symbol:
            for index, text in enumerate(content.splitlines(), start=1):
                if symbol in text:
                    line = index
                    break
        return VerificationEvidence(
            file=source["path"], symbol=symbol, line=line, detail=detail
        )

    def _endpoint_evidence(self, endpoint, source_files) -> VerificationEvidence:
        source = next(
            (item for item in source_files if item["path"] == endpoint.get("file")),
            None,
        )
        if source:
            return self._evidence(
                source,
                endpoint.get("handler"),
                f"{endpoint.get('method')} {endpoint.get('route')}",
            )
        return VerificationEvidence(
            file=endpoint.get("file", "unknown"),
            symbol=endpoint.get("handler"),
            detail=f"{endpoint.get('method')} {endpoint.get('route')}",
        )

    @staticmethod
    def _overall_status(findings) -> VerificationStatus:
        statuses = {finding.status for finding in findings}
        if VerificationStatus.FAILED in statuses:
            return VerificationStatus.FAILED
        if VerificationStatus.PARTIAL in statuses:
            return VerificationStatus.PARTIAL
        return VerificationStatus.VERIFIED

    @staticmethod
    def _unique_evidence(findings) -> list[VerificationEvidence]:
        result = []
        seen = set()
        for finding in findings:
            for evidence in finding.evidence:
                key = (evidence.file, evidence.symbol, evidence.line, evidence.detail)
                if key not in seen:
                    seen.add(key)
                    result.append(evidence)
        return result
