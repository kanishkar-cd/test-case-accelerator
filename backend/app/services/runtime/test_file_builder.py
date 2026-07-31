from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Template

from app.schemas.runtime_preparation import RuntimeExecutionTarget
from app.schemas.test_case import TestCase


TEST_MODULE_TEMPLATE = Template(r'''
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

RESULT_DIRECTORY = Path({{ result_directory }})
CAPTURED_IDENTIFIERS = {}

def _find_identifier(value, parameter):
    if isinstance(value, dict):
        direct = value.get(parameter)
        if isinstance(direct, (str, int)) and not isinstance(direct, bool):
            return direct
        resource = parameter[:-3] if parameter.endswith("_id") else parameter
        nested_resource = value.get(resource)
        if isinstance(nested_resource, dict):
            nested_id = nested_resource.get("id")
            if isinstance(nested_id, (str, int)) and not isinstance(nested_id, bool):
                return nested_id
        for nested in value.values():
            found = _find_identifier(nested, parameter)
            if found is not None:
                return found
        fallback = value.get("id")
        if isinstance(fallback, (str, int)) and not isinstance(fallback, bool):
            return fallback
    elif isinstance(value, list):
        for nested in value:
            found = _find_identifier(nested, parameter)
            if found is not None:
                return found
    return None

def _resolve_url(url_template, path_parameters, dependency_parameters):
    url = url_template
    for key, fallback in path_parameters.items():
        value = fallback
        if key in dependency_parameters:
            if key not in CAPTURED_IDENTIFIERS:
                raise AssertionError(
                    f"Prerequisite response did not provide identifier {key!r}"
                )
            value = CAPTURED_IDENTIFIERS[key]
        url = url.replace("{" + str(key) + "}", str(value))
    return url

def _execute(
    case_id, method, url_template, path_parameters, dependency_parameters,
    capture_parameters, headers, payload, expected_status, expected_body,
    expected_fields,
):
    url = _resolve_url(url_template, path_parameters, dependency_parameters)
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = {"Content-Type": "application/json", **headers}
    request = Request(url, data=body, method=method, headers=request_headers)
    started = __import__("time").perf_counter()
    try:
        response = urlopen(request, timeout=15)
        status = response.status
        raw = response.read().decode("utf-8", errors="replace")
    except HTTPError as error:
        status = error.code
        raw = error.read().decode("utf-8", errors="replace")
    except (URLError, OSError) as error:
        raise AssertionError(f"Backend unavailable: {error}") from error
    duration_ms = (__import__("time").perf_counter() - started) * 1000
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = raw
    if 200 <= status < 300:
        for parameter in capture_parameters:
            identifier = _find_identifier(parsed, parameter)
            if identifier is not None:
                CAPTURED_IDENTIFIERS[parameter] = identifier
    actual = {"status_code": status, "body": parsed}
    (RESULT_DIRECTORY / f"{case_id}.json").write_text(
        json.dumps({"actual_result": actual, "execution_time_ms": duration_ms}),
        encoding="utf-8",
    )
    assert status == expected_status, f"Expected HTTP {expected_status}, got {status}; actual={parsed!r}"
    if expected_body is not None:
        assert parsed == expected_body, f"Expected body {expected_body!r}, got {parsed!r}"
    if expected_fields:
        assert isinstance(parsed, dict), f"Expected JSON object with fields {expected_fields!r}, got {parsed!r}"
        missing = [field for field in expected_fields if field not in parsed]
        assert not missing, f"Expected response fields missing: {missing!r}; actual={parsed!r}"

{% for test in tests %}
def {{ test.function_name }}():
    _execute(
        {{ test.case_id }}, {{ test.method }}, {{ test.url_template }},
        json.loads({{ test.path_parameters_json }}),
        json.loads({{ test.dependency_parameters_json }}),
        json.loads({{ test.capture_parameters_json }}),
        json.loads({{ test.headers_json }}),
        json.loads({{ test.payload_json }}) if {{ test.has_payload }} else None,
        {{ test.expected_status }},
        json.loads({{ test.expected_body_json }}) if {{ test.has_expected_body }} else None,
        json.loads({{ test.expected_fields_json }}),
    )
{% endfor %}
'''.strip())


@dataclass(frozen=True)
class ExecutableTest:
    case_id: str
    function_name: str
    result_key: str
    method: str
    url: str
    expected_result: dict[str, Any]


@dataclass(frozen=True)
class TestBuildResult:
    test_file: Path | None
    executable: list[ExecutableTest]
    not_executable: list[dict[str, Any]]
    result_directory: Path


class TestFileBuilder:
    """Compile only explicitly described HTTP cases into a pytest module."""

    def build(
        self,
        test_cases: list[TestCase | RuntimeExecutionTarget],
        *,
        workspace: Path,
        base_url: str,
    ) -> TestBuildResult:
        result_directory = workspace / "runtime-results"
        result_directory.mkdir(parents=True, exist_ok=True)
        candidates, rejected = [], []
        used_names: set[str] = set()
        for case in test_cases:
            case_id = (
                case.test_case_id
                if isinstance(case, RuntimeExecutionTarget) else case.id
            )
            specification, reason = self._http_specification(case, base_url)
            if specification is None:
                rejected.append(self._not_executable(case, reason or "Missing runtime information"))
                continue
            name = self._function_name(case_id, used_names)
            used_names.add(name)
            candidates.append({
                "function_name": name,
                "case_id_value": case_id,
                "specification": specification,
            })
        ordered_candidates = self._resolve_dependencies(candidates)
        compiled, executable = [], []
        for candidate in ordered_candidates:
            specification = candidate["specification"]
            name = candidate["function_name"]
            case_id = candidate["case_id_value"]
            compiled.append({
                "function_name": name,
                "case_id": repr(name),
                "method": repr(specification["method"]),
                "url_template": repr(specification["url_template"]),
                "path_parameters_json": repr(json.dumps(
                    specification["path_parameters"]
                )),
                "dependency_parameters_json": repr(json.dumps(
                    specification["dependency_parameters"]
                )),
                "capture_parameters_json": repr(json.dumps(
                    specification["capture_parameters"]
                )),
                "headers_json": repr(json.dumps(specification["headers"])),
                "payload_json": repr(json.dumps(specification["payload"])),
                "has_payload": repr(specification["payload"] is not None),
                "expected_status": specification["expected_status"],
                "expected_body_json": repr(json.dumps(
                    specification["expected_body"]
                )),
                "has_expected_body": repr(
                    specification["expected_body"] is not None
                ),
                "expected_fields_json": repr(json.dumps(
                    specification["expected_fields"]
                )),
            })
            executable.append(ExecutableTest(
                case_id=case_id,
                function_name=name,
                result_key=name,
                method=specification["method"],
                url=specification["url"],
                expected_result={
                    "status_code": specification["expected_status"],
                    "body": specification["expected_body"],
                },
            ))
        test_file = None
        if compiled:
            test_file = workspace / "test_runtime_generated.py"
            test_file.write_text(
                TEST_MODULE_TEMPLATE.render(
                    tests=compiled, result_directory=repr(str(result_directory))
                ) + "\n",
                encoding="utf-8",
            )
        return TestBuildResult(test_file, executable, rejected, result_directory)

    def _http_specification(
        self, case: TestCase | RuntimeExecutionTarget, base_url: str
    ) -> tuple[dict[str, Any] | None, str | None]:
        if isinstance(case, RuntimeExecutionTarget):
            return self._prepared_http_specification(case, base_url)
        trace = dict(case.traceability or {})
        route_reference = next(
            (item for item in trace.get("api_routes", []) if isinstance(item, dict)), {}
        )
        route = trace.get("route") or trace.get("endpoint") or route_reference.get("route")
        method = trace.get("method") or route_reference.get("method")
        if not isinstance(route, str) or not route.startswith("/"):
            return None, "A verified HTTP route is required"
        if not isinstance(method, str) or method.upper() not in {
            "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"
        }:
            return None, "A supported HTTP method is required"
        path_parameters = trace.get("path_parameters", {})
        if not isinstance(path_parameters, dict):
            return None, "path_parameters must be an object"
        for key, value in path_parameters.items():
            route = route.replace("{" + str(key) + "}", str(value))
        if re.search(r"\{[^{}]+\}", route):
            return None, "Concrete values for all route parameters are required"
        expected_status = trace.get("expected_status") or trace.get("status_code")
        if not isinstance(expected_status, int):
            explicit = re.search(
                r"\bHTTP\s+([1-5]\d\d)\b",
                " ".join(case.expected_results), re.IGNORECASE,
            )
            expected_status = int(explicit.group(1)) if explicit else None
        if not isinstance(expected_status, int):
            return None, "An explicit expected HTTP status is required"
        payload = trace.get("request_payload", trace.get("payload"))
        if method.upper() in {"POST", "PUT", "PATCH"} and payload is None:
            return None, "A request payload is required for this HTTP method"
        if payload is not None and not isinstance(payload, (dict, list)):
            return None, "The request payload must be JSON-compatible"
        query = trace.get("query_parameters")
        if query is not None:
            if not isinstance(query, dict):
                return None, "query_parameters must be an object"
            from urllib.parse import urlencode
            route = f"{route}?{urlencode(query)}"
        return {
            "method": method.upper(),
            "url": base_url.rstrip("/") + route,
            "url_template": base_url.rstrip("/") + (
                trace.get("route")
                or trace.get("endpoint")
                or route_reference.get("route")
            ) + (
                f"?{urlencode(query)}" if query is not None else ""
            ),
            "path_parameters": path_parameters,
            "payload": payload,
            "expected_status": expected_status,
            "expected_body": trace.get("expected_response"),
            "expected_fields": trace.get("expected_response_fields", []),
            "headers": (
                trace.get("required_headers", trace.get("headers", {}))
                if isinstance(
                    trace.get("required_headers", trace.get("headers", {})),
                    dict,
                )
                else {}
            ),
        }, None

    @staticmethod
    def _prepared_http_specification(
        case: RuntimeExecutionTarget, base_url: str
    ) -> tuple[dict[str, Any] | None, str | None]:
        route = case.route
        method = case.http_method
        if not case.executable or case.issues:
            return None, "Runtime Preparation did not mark this test executable"
        if not isinstance(route, str) or not route.startswith("/"):
            return None, "A prepared HTTP route is required"
        if not isinstance(method, str) or method.upper() not in {
            "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"
        }:
            return None, "A supported prepared HTTP method is required"
        route_template = route
        resolved_route = route
        for key, value in case.path_parameters.items():
            resolved_route = resolved_route.replace(
                "{" + str(key) + "}", str(value)
            )
        if re.search(r"\{[^{}]+\}", resolved_route):
            return None, "Prepared route parameters are incomplete"
        if case.expected_http_status is None:
            return None, "A prepared expected HTTP status is required"
        if case.query_parameters:
            from urllib.parse import urlencode
            query = urlencode(case.query_parameters)
            route_template = f"{route_template}?{query}"
            resolved_route = f"{resolved_route}?{query}"
        return {
            "method": method.upper(),
            "url": base_url.rstrip("/") + resolved_route,
            "url_template": base_url.rstrip("/") + route_template,
            "path_parameters": dict(case.path_parameters),
            "payload": case.request_payload,
            "expected_status": case.expected_http_status,
            "expected_body": case.expected_response,
            "expected_fields": list(case.expected_response_fields),
            "headers": dict(case.required_headers),
        }, None

    @staticmethod
    def _resolve_dependencies(
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Attach resource-ID dependencies and return a stable topological order."""
        dependencies: dict[int, list[int]] = {
            index: [] for index in range(len(candidates))
        }
        for candidate in candidates:
            specification = candidate["specification"]
            specification["dependency_parameters"] = []
            specification["capture_parameters"] = []

        for dependent_index, dependent in enumerate(candidates):
            specification = dependent["specification"]
            template = specification["url_template"].split("?", 1)[0]
            for parameter in re.findall(r"\{([^{}:]+)(?::[^{}]+)?\}", template):
                collection_url = template.split(
                    "{" + parameter, 1
                )[0].rstrip("/")
                creator_index = next(
                    (
                        index
                        for index, candidate in enumerate(candidates)
                        if index != dependent_index
                        and candidate["specification"]["method"] == "POST"
                        and candidate["specification"]["url_template"].split(
                            "?", 1
                        )[0].rstrip("/") == collection_url
                    ),
                    None,
                )
                if creator_index is None:
                    continue
                specification["dependency_parameters"].append(parameter)
                creator_specification = candidates[
                    creator_index
                ]["specification"]
                if parameter not in creator_specification["capture_parameters"]:
                    creator_specification["capture_parameters"].append(parameter)
                dependencies[dependent_index].append(creator_index)

        ordered_indices: list[int] = []
        visiting: set[int] = set()
        visited: set[int] = set()

        def visit(index: int) -> None:
            if index in visited:
                return
            if index in visiting:
                return
            visiting.add(index)
            for prerequisite in dependencies[index]:
                visit(prerequisite)
            visiting.remove(index)
            visited.add(index)
            ordered_indices.append(index)

        for index in range(len(candidates)):
            visit(index)
        return [candidates[index] for index in ordered_indices]

    @staticmethod
    def _function_name(case_id: str, used: set[str]) -> str:
        base = "test_" + re.sub(r"[^A-Za-z0-9_]", "_", case_id).strip("_").casefold()
        base = base if base != "test_" else "test_generated"
        candidate, index = base, 2
        while candidate in used:
            candidate, index = f"{base}_{index}", index + 1
        return candidate

    @staticmethod
    def _not_executable(
        case: TestCase | RuntimeExecutionTarget, reason: str
    ) -> dict[str, Any]:
        expected = (
            {"status_code": case.expected_http_status,
             "body": case.expected_response}
            if isinstance(case, RuntimeExecutionTarget)
            else {"description": case.expected_results}
        )
        return {
            "test_case_id": (
                case.test_case_id
                if isinstance(case, RuntimeExecutionTarget) else case.id
            ),
            "runtime_status": "NotExecutable",
            "expected_result": expected,
            "actual_result": None,
            "assertion_failure": reason,
            "logs": None,
            "execution_time_ms": 0.0,
        }
