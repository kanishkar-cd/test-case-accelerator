"""Prepare optimized tests for the later runtime-validation stage."""

from __future__ import annotations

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
            source,
            trace,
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
            values = {
                RuntimePreparationService._status(item) for item in value
            } - {None}
            return values.pop() if len(values) == 1 else None
        if isinstance(value, bool):
            return None
        if isinstance(value, int) and 100 <= value <= 599:
            return value
        if isinstance(value, str) and value.isdigit():
            parsed = int(value)
            return parsed if 100 <= parsed <= 599 else None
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
            endpoint,
            trace,
            reference,
            keys=(
                "expected_http_status",
                "expected_status",
                "status_code",
                "success_status_code",
                "status_codes",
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
        candidates = (
            endpoint.get("success_status_codes", [])
            if category == "positive"
            else endpoint.get("error_status_codes", [])
            if category in {"negative", "security", "exception/integration"}
            else []
        )
        return cls._status(candidates)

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
        if isinstance(examples, list) and len(examples) == 1:
            return deepcopy(examples[0])
        if examples:
            return None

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
            if isinstance(field_examples, list) and len(field_examples) == 1:
                result[field["name"]] = deepcopy(field_examples[0])
            elif field_examples:
                return None
            elif field.get("has_default") is True:
                result[field["name"]] = deepcopy(field.get("default"))
            elif field.get("required", True):
                return None
        return result

    @staticmethod
    def _text(value: Any) -> str | None:
        return value.strip() if isinstance(value, str) and value.strip() else None
