"""Prepare optimized tests for the later runtime-validation stage."""

from __future__ import annotations

import ast
from copy import deepcopy
import re
from typing import Any

from app.schemas.runtime_preparation import (
    RuntimeExecutionPlan,
    RuntimeExecutionTarget,
    RuntimePreparationIssue,
)
from app.schemas.test_case import TestCase


class RuntimePreparationService:
    """Convert an optimized suite into a non-mutating runtime execution plan."""

    def prepare(
        self,
        optimized_test_suite: list[TestCase | dict[str, Any]],
        code_understanding: dict[str, Any],
    ) -> RuntimeExecutionPlan:
        endpoints = code_understanding.get("api_endpoints", [])
        models = code_understanding.get("data_models", [])
        pydantic_schemas = code_understanding.get("pydantic_schemas", [])
        targets = [
            self._prepare_test(
                TestCase.model_validate(item),
                endpoints,
                models,
                pydantic_schemas,
            )
            for item in optimized_test_suite
        ]
        issues = [
            issue for target in targets for issue in target.issues
        ]
        prepared = sum(target.executable for target in targets)
        return RuntimeExecutionPlan(
            targets=targets,
            issues=issues,
            total_tests=len(targets),
            prepared_tests=prepared,
            unresolved_tests=len(targets) - prepared,
        )

    def _prepare_test(
        self,
        case: TestCase,
        endpoints: list[dict[str, Any]],
        models: list[dict[str, Any]],
        pydantic_schemas: list[dict[str, Any]],
    ) -> RuntimeExecutionTarget:
        trace = deepcopy(case.traceability or {})

        references = [
            item for item in trace.get("api_routes", [])
            if isinstance(item, dict)
        ]
        reference = references[0] if references else {}
        endpoint = self._exact_endpoint(trace, endpoints)
        if endpoint is not None and not self._targets_http_endpoint(
            trace, endpoint
        ):
            endpoint = None
        if endpoint is None:
            issue = RuntimePreparationIssue(
                test_case_id=case.id,
                code="non_http_test",
                message=(
                    "Test does not target a Stage 3 HTTP endpoint and is not "
                    "eligible for HTTP runtime validation"
                ),
            )
            return RuntimeExecutionTarget(
                test_case_id=case.id,
                executable=False,
                traceability=trace,
                issues=[issue],
            )
        source = endpoint or {}

        # Stage 3 endpoint metadata is authoritative; traceability is fallback.
        route = self._text(source.get("route")) or self._text(
            trace.get("route")
        ) or self._text(reference.get("route"))
        method = self._text(source.get("method")) or self._text(
            trace.get("method")
        ) or self._text(reference.get("method"))
        if method:
            method = method.upper()

        status = self._resolve_status(case, source, trace, reference)
        path_parameters, _ = self._parameters(
            self._first(
                source, trace, reference, keys=("path_parameters",)
            )
        )
        query_parameters, unresolved_query = self._parameters(
            self._first(
                source, trace, reference, keys=("query_parameters",)
            )
        )

        request_model = (
            self._text(source.get("request_model"))
            or self._text(source.get("request_type"))
            or self._text(trace.get("request_model"))
        )
        response_model = (
            self._text(source.get("response_model"))
            or self._text(source.get("response_type"))
            or self._text(trace.get("response_model"))
        )
        payload = self._first(
            trace,
            source,
            reference,
            keys=("request_payload", "request_example", "body"),
        )
        if payload is None:
            payload = self._structured_model_value(
                pydantic_schemas, request_model
            )
        if payload is None:
            payload = self._model_example(models, request_model)
        expected_response = self._first(
            source,
            trace,
            reference,
            keys=("expected_response", "response_example"),
        )
        if expected_response is None:
            expected_response = self._structured_model_value(
                pydantic_schemas, response_model
            )
        if expected_response is None:
            expected_response = self._model_example(models, response_model)

        issues = []
        if route is None:
            issues.append(RuntimePreparationIssue(
                test_case_id=case.id,
                code="route_unresolved",
                message="No exact route reference could be resolved",
            ))
        if method is None:
            issues.append(RuntimePreparationIssue(
                test_case_id=case.id,
                code="http_method_unresolved",
                message="No exact HTTP method reference could be resolved",
            ))
        if status is None:
            issues.append(RuntimePreparationIssue(
                test_case_id=case.id,
                code="expected_status_unresolved",
                message="No supported expected HTTP status was found",
            ))

        placeholders = set()
        if route:
            placeholders = {
                value.split(":", 1)[0]
                for value in re.findall(r"\{([^{}]+)\}", route)
            }
        missing_path = sorted(placeholders - path_parameters.keys())
        if missing_path:
            issues.append(RuntimePreparationIssue(
                test_case_id=case.id,
                code="path_parameters_unresolved",
                message=(
                    "No supported value was found for path parameter(s): "
                    + ", ".join(missing_path)
                ),
            ))
        if unresolved_query:
            issues.append(RuntimePreparationIssue(
                test_case_id=case.id,
                code="query_parameters_unresolved",
                message=(
                    "No supported value was found for query parameter(s): "
                    + ", ".join(sorted(unresolved_query))
                ),
            ))

        payload_required = (
            method in {"POST", "PUT", "PATCH"}
            or request_model is not None
            or any(key in source for key in ("request_payload", "request_type"))
        )
        if payload_required and payload is None:
            issues.append(RuntimePreparationIssue(
                test_case_id=case.id,
                code="request_payload_unresolved",
                message="No supported request payload or model example was found",
            ))

        executable = not issues
        return RuntimeExecutionTarget(
            test_case_id=case.id,
            route=route,
            http_method=method,
            expected_http_status=status,
            path_parameters=path_parameters,
            query_parameters=query_parameters,
            request_payload=deepcopy(payload),
            expected_response=deepcopy(expected_response),
            executable=executable,
            traceability=trace,
            issues=issues,
        )

    @staticmethod
    def _targets_http_endpoint(
        trace: dict[str, Any],
        endpoint: dict[str, Any],
    ) -> bool:
        explicit_symbol = RuntimePreparationService._text(
            trace.get("symbol")
        )
        if explicit_symbol is not None:
            return endpoint.get("handler") == explicit_symbol
        if trace.get("route"):
            return endpoint.get("route") == trace.get("route")
        return any(
            isinstance(reference, dict)
            and reference.get("route") == endpoint.get("route")
            and (
                reference.get("handler") is None
                or reference.get("handler") == endpoint.get("handler")
            )
            for reference in (
                trace.get("api_routes", [])
                if isinstance(trace.get("api_routes"), list)
                else []
            )
        )

    @staticmethod
    def _exact_endpoint(
        trace: dict[str, Any], endpoints: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        explicit_route = trace.get("route")
        if explicit_route:
            route_matches = [
                endpoint for endpoint in endpoints
                if endpoint.get("route") == explicit_route
            ]
            explicit_method = RuntimePreparationService._text(
                trace.get("method")
            )
            match = next(
                (
                    endpoint for endpoint in route_matches
                    if explicit_method is not None
                    and RuntimePreparationService._text(
                        endpoint.get("method")
                    )
                    and endpoint["method"].upper() == explicit_method.upper()
                ),
                None,
            )
            match = match or next(iter(route_matches), None)
            if match is not None:
                return match

        # An explicit primary symbol is an exact endpoint identity, unlike the
        # broader candidate-symbol collection used only as a final fallback.
        explicit_symbol = trace.get("symbol")
        if explicit_symbol:
            match = next(
                (
                    endpoint for endpoint in endpoints
                    if endpoint.get("handler") == explicit_symbol
                ),
                None,
            )
            if match is not None:
                return match

        references = trace.get("api_routes", [])
        references = references if isinstance(references, list) else []

        # Candidate order is meaningful. Resolve each reference against Stage 3
        # before considering the next candidate instead of scanning endpoints
        # for membership in an unordered collection.
        for reference in references:
            if not isinstance(reference, dict):
                continue
            route = reference.get("route")
            method = RuntimePreparationService._text(reference.get("method"))
            handler = reference.get("handler")
            exact = next(
                (
                    endpoint for endpoint in endpoints
                    if route
                    and endpoint.get("route") == route
                    and (
                        method is None
                        or (
                            RuntimePreparationService._text(
                                endpoint.get("method")
                            )
                            and endpoint["method"].upper() == method.upper()
                        )
                    )
                    and (
                        handler is None
                        or endpoint.get("handler") == handler
                    )
                ),
                None,
            )
            if exact is not None:
                return exact
            route_match = next(
                (
                    endpoint for endpoint in endpoints
                    if route and endpoint.get("route") == route
                ),
                None,
            )
            if route_match is not None:
                return route_match

        symbols = {
            *(
                trace.get("symbols", [])
                if isinstance(trace.get("symbols"), list)
                else []
            ),
        } - {None}
        symbols.update(
            item.get("handler")
            for item in references
            if isinstance(item, dict) and item.get("handler")
        )
        return next(
            (
                endpoint
                for endpoint in endpoints
                if endpoint.get("handler") in symbols
            ),
            None,
        )

    @staticmethod
    def _first(
        *sources: dict[str, Any], keys: tuple[str, ...]
    ) -> Any:
        for source in sources:
            for key in keys:
                if key in source and source[key] is not None:
                    return deepcopy(source[key])
        return None

    @staticmethod
    def _status(value: Any) -> int | None:
        if isinstance(value, list):
            values = sorted({
                RuntimePreparationService._status(item) for item in value
            } - {None})
            return values[0] if values else None
        if isinstance(value, bool):
            return None
        if isinstance(value, int) and 100 <= value <= 599:
            return value
        if isinstance(value, str) and value.isdigit():
            parsed = int(value)
            return parsed if 100 <= parsed <= 599 else None
        return None

    @classmethod
    def _statuses(cls, value: Any) -> list[int]:
        values = value if isinstance(value, list) else [value]
        return sorted({
            status
            for item in values
            if (status := cls._status(item)) is not None
        })

    @classmethod
    def _status_candidates(
        cls,
        sources: tuple[dict[str, Any], ...],
        keys: tuple[str, ...],
    ) -> list[int]:
        for source in sources:
            for key in keys:
                statuses = cls._statuses(source.get(key))
                if statuses:
                    return statuses
        return []

    @staticmethod
    def _select_status(
        statuses: list[int],
        preferred: tuple[int, ...],
        ranges: tuple[tuple[int, int], ...],
    ) -> int | None:
        for status in preferred:
            if status in statuses:
                return status
        for minimum, maximum in ranges:
            ranged = [
                status for status in statuses
                if minimum <= status <= maximum
            ]
            if ranged:
                return min(ranged)
        return None

    @classmethod
    def _resolve_status(
        cls,
        case: TestCase,
        endpoint: dict[str, Any],
        trace: dict[str, Any],
        reference: dict[str, Any],
    ) -> int | None:
        explicit = cls._status(cls._first(
            trace,
            reference,
            endpoint,
            keys=(
                "expected_http_status",
                "expected_status",
                "status_code",
            ),
        ))
        if explicit is not None:
            return explicit

        case_text = " ".join([
            case.title,
            case.description,
            *case.steps,
            *case.expected_results,
        ])
        mapped_statuses = {
            cls._status(item.get("status_code"))
            for item in endpoint.get("exception_status_mappings", [])
            if isinstance(item, dict)
            and isinstance(item.get("exception"), str)
            and re.search(
                rf"\b{re.escape(item['exception'])}\b", case_text
            )
        } - {None}
        if len(mapped_statuses) == 1:
            return mapped_statuses.pop()

        category = case.category.value
        sources = (endpoint, trace, reference)
        if category in {"positive", "boundary"}:
            candidates = cls._status_candidates(
                sources,
                ("success_status_code", "success_status_codes"),
            )
            selected = cls._select_status(
                candidates,
                preferred=(200, 201),
                ranges=((200, 299),),
            )
            return selected or cls._default_http_status(endpoint)
        if category in {"negative", "security", "exception/integration"}:
            candidates = cls._status_candidates(
                sources,
                ("error_status_code", "error_status_codes"),
            )
            selected = cls._select_status(
                candidates,
                preferred=(400, 401, 403, 404),
                ranges=((400, 499), (500, 599)),
            )
            return selected or cls._default_http_status(endpoint)
        candidates = cls._status_candidates(
            sources,
            ("status_code", "status_codes"),
        )
        return cls._status(candidates) or cls._default_http_status(endpoint)

    @staticmethod
    def _default_http_status(endpoint: dict[str, Any]) -> int | None:
        method = RuntimePreparationService._text(endpoint.get("method"))
        if method and method.upper() in {
            "GET", "POST", "PUT", "PATCH", "DELETE"
        }:
            return 200
        return None

    @staticmethod
    def _parameters(value: Any) -> tuple[dict[str, Any], set[str]]:
        if value is None:
            return {}, set()
        if isinstance(value, list):
            names = {item for item in value if isinstance(item, str)}
            return {}, names
        if not isinstance(value, dict):
            return {}, set()

        resolved: dict[str, Any] = {}
        unresolved: set[str] = set()
        for name, specification in value.items():
            if isinstance(specification, dict):
                found = False
                for key in ("value", "default", "example"):
                    if key in specification and specification[key] is not None:
                        resolved[name] = deepcopy(specification[key])
                        found = True
                        break
                if not found:
                    unresolved.add(name)
            elif specification is not None:
                resolved[name] = deepcopy(specification)
            else:
                unresolved.add(name)
        return resolved, unresolved

    @staticmethod
    def _model_example(
        models: list[dict[str, Any]], model_name: str | None
    ) -> Any:
        if model_name is None:
            return None
        model = next(
            (
                item for item in models
                if isinstance(item, dict)
                and item.get("name") == model_name
            ),
            None,
        )
        if model is None:
            return None
        for key in ("example", "request_example", "response_example",
                    "defaults", "field_defaults"):
            if key in model and model[key] is not None:
                return deepcopy(model[key])
        fields = model.get("fields")
        if not isinstance(fields, dict):
            return None
        values, unresolved = RuntimePreparationService._parameters(fields)
        return values if values and not unresolved else None

    @staticmethod
    def _structured_model_value(
        schemas: list[dict[str, Any]], model_name: str | None
    ) -> Any:
        if model_name is None:
            return None
        schema = next(
            (
                item for item in schemas
                if isinstance(item, dict)
                and item.get("name") == model_name
            ),
            None,
        )
        if schema is None:
            return None

        examples = schema.get("examples", [])
        if isinstance(examples, list) and examples:
            return deepcopy(examples[0])

        fields = schema.get("fields")
        if not isinstance(fields, list):
            return None
        result: dict[str, Any] = {}
        for field in fields:
            if not isinstance(field, dict) or not isinstance(
                field.get("name"), str
            ):
                return None
            field_examples = field.get("examples", [])
            if isinstance(field_examples, list) and field_examples:
                result[field["name"]] = deepcopy(field_examples[0])
            elif field.get("has_default") is True:
                result[field["name"]] = deepcopy(field.get("default"))
            elif field.get("required", True):
                synthesized = RuntimePreparationService._synthesized_value(
                    field.get("type")
                )
                if synthesized is _UNRESOLVED:
                    return None
                result[field["name"]] = synthesized
        return result

    @staticmethod
    def _synthesized_value(field_type: Any) -> Any:
        if not isinstance(field_type, str) or not field_type.strip():
            return _UNRESOLVED
        value = field_type.strip()
        normalized = value.casefold().replace("typing.", "")

        literal = re.search(r"\bliteral\s*\[(.*)\]\s*$", value, re.I)
        if literal:
            try:
                members = ast.literal_eval(f"[{literal.group(1)}]")
            except (SyntaxError, ValueError):
                return _UNRESOLVED
            return deepcopy(members[0]) if members else _UNRESOLVED

        if re.search(r"\bemailstr\b", normalized):
            return "user@example.com"
        if re.search(r"\buuid\b", normalized):
            return "00000000-0000-0000-0000-000000000001"
        if re.search(r"\bdatetime\b", normalized):
            return "2026-01-01T00:00:00Z"
        if re.search(r"\bdate\b", normalized):
            return "2026-01-01"
        if re.search(r"\b(?:list|sequence|set|tuple)\s*(?:\[|$)", normalized):
            return []
        if re.search(r"\b(?:dict|mapping)\s*(?:\[|$)", normalized):
            return {}
        if re.search(r"\bbool\b", normalized):
            return True
        if re.search(r"\bfloat\b", normalized):
            return 1.0
        if re.search(r"\bint\b", normalized):
            return 1
        if re.search(r"\bstr\b", normalized):
            return "example"
        return _UNRESOLVED

    @staticmethod
    def _text(value: Any) -> str | None:
        return value.strip() if isinstance(value, str) and value.strip() else None


_UNRESOLVED = object()
