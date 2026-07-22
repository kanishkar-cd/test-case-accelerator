"""Deterministic verification of generated tests against Stage 3/source facts."""

from __future__ import annotations

import re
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

    _setup_navigation_prefixes = (
        "access ",
        "go to ",
        "given ",
        "launch ",
        "log in ",
        "login ",
        "navigate ",
        "open ",
        "prepare ",
        "set up ",
        "setup ",
        "start ",
        "visit ",
    )
    _action_markers = (
        "assert",
        "call",
        "check",
        "choose",
        "click",
        "confirm",
        "create",
        "delete",
        "download",
        "enter",
        "request",
        "select",
        "send",
        "submit",
        "update",
        "upload",
        "verify",
    )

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
        uncovered_steps = self._uncovered_action_steps(
            case.steps, case.expected_results
        )
        if uncovered_steps:
            findings.append(
                self._finding(
                    "test_structure",
                    VerificationStatus.FAILED,
                    (
                        f"{uncovered_steps} action or verification step(s) "
                        "lack an expected result"
                    ),
                )
            )

        trace = case.traceability or {}
        route_reference = self._first_dict(trace.get("api_routes"))
        file_name = self._text(trace, "file", "path") or self._first_string(
            trace.get("source_files")
        )
        symbol = self._text(trace, "symbol", "handler") or self._first_string(
            trace.get("symbols")
        )
        route = self._text(trace, "route", "endpoint") or self._text(
            route_reference, "route"
        )
        method = self._text(trace, "method") or self._text(route_reference, "method")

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
        evidence = self._unique_evidence(findings)
        confidence = self._confidence(status, findings, evidence)
        return TestCaseVerification(
            test_case_id=case.id,
            status=status,
            confidence=confidence,
            evidence=evidence,
            findings=findings,
        )

    @staticmethod
    def _confidence(status, findings, evidence) -> float:
        conclusive = sum(item.status != VerificationStatus.PARTIAL for item in findings)
        located = sum(item.line is not None for item in evidence)
        if status == VerificationStatus.VERIFIED:
            score = 0.68 + min(conclusive, 4) * 0.055 + min(located, 2) * 0.035
        elif status == VerificationStatus.FAILED:
            score = 0.72 + min(conclusive, 3) * 0.06 + min(located, 1) * 0.03
        else:
            score = 0.38 + min(conclusive, 2) * 0.07 + min(located, 1) * 0.04
        return round(min(score, 0.98), 3)

    @classmethod
    def _uncovered_action_steps(
        cls,
        steps: list[str],
        expected_results: list[str],
    ) -> int:
        actionable_count = sum(not cls._is_setup_or_navigation(step) for step in steps)
        has_meaningful_outcome = any(result.strip() for result in expected_results)
        # One outcome may describe the result of a contiguous sequence of actions;
        # list lengths do not encode a positional step-to-result relationship.
        return 0 if has_meaningful_outcome else actionable_count

    @classmethod
    def _is_setup_or_navigation(cls, step: str) -> bool:
        normalized = re.sub(
            r"^(?:step\s*)?\d+[.):\-]?\s*",
            "",
            " ".join(step.casefold().split()),
        )
        if not normalized.startswith(cls._setup_navigation_prefixes):
            return False
        return not any(
            re.search(rf"\b{re.escape(marker)}\b", normalized)
            for marker in cls._action_markers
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
    def _first_string(value: Any) -> str | None:
        if isinstance(value, list):
            return next(
                (
                    item.strip()
                    for item in value
                    if isinstance(item, str) and item.strip()
                ),
                None,
            )
        return None

    @staticmethod
    def _first_dict(value: Any) -> dict[str, Any]:
        if isinstance(value, list):
            return next((item for item in value if isinstance(item, dict)), {})
        return {}

    @staticmethod
    def _finding(check, status, detail, evidence=None) -> VerificationFinding:
        return VerificationFinding(
            check=check, status=status, detail=detail, evidence=evidence or []
        )

    @staticmethod
    def _evidence(source, symbol, detail) -> VerificationEvidence:
        content = source.get("content", "")
        line = next(
            (
                index
                for index, text in enumerate(content.splitlines(), start=1)
                if (symbol and symbol in text) or (not symbol and text.strip())
            ),
            None,
        )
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
