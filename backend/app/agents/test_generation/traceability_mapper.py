"""Deterministic Stage 3 artifact mapping for generated test cases."""

from __future__ import annotations

import re
from typing import Any

from app.schemas.test_case import TestCase

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+")
STOP_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "test",
    "case",
}


class TraceabilityMapper:
    """Attach relevant, structured Stage 3 references without changing TestCase."""

    def map(
        self,
        test_cases: list[TestCase],
        stage3_payload: dict[str, Any],
    ) -> list[TestCase]:
        return [self._map_case(case, stage3_payload) for case in test_cases]

    def _map_case(self, case: TestCase, stage3: dict[str, Any]) -> TestCase:
        case_text = " ".join(
            [case.title, case.description, *case.steps, *case.expected_results]
        )
        tokens = self._tokens(case_text)
        endpoints = self._matches(tokens, stage3.get("api_endpoints", []))
        rules = self._matches(tokens, stage3.get("business_rules", []))
        flows = self._matches(tokens, stage3.get("execution_flows", []))
        targets = self._matches(tokens, stage3.get("test_targets", []))
        analyzed_files = self._matches(tokens, stage3.get("analyzed_files", []))

        trace = dict(case.traceability or {})
        trace["api_routes"] = self._merge_items(
            trace.get("api_routes"),
            [self._endpoint_reference(item) for item in endpoints],
        )
        trace["business_rules"] = self._merge_items(trace.get("business_rules"), rules)
        trace["execution_flows"] = self._merge_items(
            trace.get("execution_flows"), flows
        )

        files = self._string_list(trace.get("source_files"))
        symbols = self._string_list(trace.get("symbols"))
        for item in [*endpoints, *rules, *flows, *targets, *analyzed_files]:
            files.extend(self._files(item))
            symbols.extend(self._symbols(item))
        trace["source_files"] = self._unique(files)
        trace["symbols"] = self._unique(symbols)

        # Singular aliases preserve Stage 5's existing deterministic contract.
        primary_endpoint = endpoints[0] if endpoints else None
        primary_target = targets[0] if targets else None
        if primary_endpoint:
            self._set_missing(trace, "route", primary_endpoint.get("route"))
            self._set_missing(trace, "method", primary_endpoint.get("method"))
            self._set_missing(trace, "file", primary_endpoint.get("file"))
            self._set_missing(trace, "symbol", primary_endpoint.get("handler"))
            self._set_missing(
                trace, "request_model", primary_endpoint.get("request_type")
            )
            self._set_missing(
                trace, "response_model", primary_endpoint.get("response_type")
            )
        elif primary_target:
            self._set_missing(trace, "file", primary_target.get("file"))
            self._set_missing(trace, "symbol", primary_target.get("symbol"))
        elif trace["source_files"]:
            self._set_missing(trace, "file", trace["source_files"][0])
            if trace["symbols"]:
                self._set_missing(trace, "symbol", trace["symbols"][0])

        # Remove only null aliases; collection keys are always present.
        trace = {key: value for key, value in trace.items() if value is not None}
        return case.model_copy(update={"traceability": trace})

    def _matches(
        self, tokens: set[str], candidates: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        scored = [
            (len(tokens & self._tokens(self._flatten(candidate))), index, candidate)
            for index, candidate in enumerate(candidates)
        ]
        return [
            candidate
            for score, _, candidate in sorted(
                scored, key=lambda item: (-item[0], item[1])
            )
            if score > 0
        ][:3]

    @staticmethod
    def _flatten(value: Any) -> str:
        if isinstance(value, dict):
            return " ".join(
                TraceabilityMapper._flatten(item) for item in value.values()
            )
        if isinstance(value, list):
            return " ".join(TraceabilityMapper._flatten(item) for item in value)
        return str(value or "")

    @staticmethod
    def _tokens(value: str) -> set[str]:
        return {
            token.casefold()
            for token in TOKEN_PATTERN.findall(value.replace("_", " "))
            if token.casefold() not in STOP_WORDS and len(token) > 1
        }

    @staticmethod
    def _endpoint_reference(item: dict[str, Any]) -> dict[str, Any]:
        return {
            key: item.get(key)
            for key in (
                "method",
                "route",
                "handler",
                "file",
                "request_type",
                "response_type",
            )
            if item.get(key) is not None
        }

    @staticmethod
    def _files(item: dict[str, Any]) -> list[str]:
        files = item.get("files", [])
        if isinstance(files, str):
            files = [files]
        file_name = item.get("file") or item.get("path")
        return [*files, *([file_name] if isinstance(file_name, str) else [])]

    @staticmethod
    def _symbols(item: dict[str, Any]) -> list[str]:
        symbols = item.get("symbols", [])
        if isinstance(symbols, str):
            symbols = [symbols]
        for key in ("symbol", "handler"):
            if isinstance(item.get(key), str):
                symbols = [*symbols, item[key]]
        return symbols

    @staticmethod
    def _string_list(value: Any) -> list[str]:
        if isinstance(value, str):
            return [value]
        return [item for item in (value or []) if isinstance(item, str)]

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        return list(dict.fromkeys(value for value in values if value))

    @staticmethod
    def _set_missing(trace: dict[str, Any], key: str, value: Any) -> None:
        if not trace.get(key) and value is not None:
            trace[key] = value

    @staticmethod
    def _merge_items(
        existing: Any, added: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        items = [item for item in (existing or []) if isinstance(item, dict)]
        for item in added:
            if item not in items:
                items.append(item)
        return items
