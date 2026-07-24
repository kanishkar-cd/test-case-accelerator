from copy import deepcopy

from app.services.runtime.runtime_preparation_service import (
    RuntimePreparationService,
)


def _case(case_id: str, traceability: dict) -> dict:
    return {
        "id": case_id,
        "title": "Runtime candidate",
        "description": "Prepare without mutation",
        "category": "positive",
        "priority": "high",
        "severity": "major",
        "steps": ["Send request"],
        "expected_results": ["Request succeeds"],
        "traceability": traceability,
    }


def test_preparation_resolves_executable_http_spec_without_mutation() -> None:
    suite = [_case("TC-1", {
        "symbol": "update_project",
        "source_files": ["app/projects.py"],
    })]
    original = deepcopy(suite)
    stage3 = {
        "api_endpoints": [{
            "route": "/projects/{project_id}",
            "method": "PATCH",
            "handler": "update_project",
            "file": "app/projects.py",
            "expected_http_status": 200,
            "path_parameters": {"project_id": {"example": 42}},
            "query_parameters": {"notify": {"default": True}},
            "request_type": "ProjectUpdate",
            "response_type": "ProjectResponse",
        }],
        "data_models": [
            {"name": "ProjectUpdate", "example": {"name": "Updated"}},
            {
                "name": "ProjectResponse",
                "example": {"id": 42, "name": "Updated"},
            },
        ],
    }

    plan = RuntimePreparationService().prepare(suite, stage3)

    assert suite == original
    assert plan.total_tests == 1
    assert plan.prepared_tests == 1
    assert plan.unresolved_tests == 0
    assert plan.targets[0].route == "/projects/{project_id}"
    assert plan.targets[0].http_method == "PATCH"
    assert plan.targets[0].expected_http_status == 200
    assert plan.targets[0].path_parameters == {"project_id": 42}
    assert plan.targets[0].query_parameters == {"notify": True}
    assert plan.targets[0].request_payload == {"name": "Updated"}
    assert plan.targets[0].expected_response == {
        "id": 42, "name": "Updated"
    }
    assert plan.targets[0].executable is True
    assert plan.targets[0].traceability == suite[0]["traceability"]


def test_preparation_reports_unresolved_route() -> None:
    suite = [_case("TC-1", {"source_files": ["worker.py"]})]

    plan = RuntimePreparationService().prepare(suite, {"api_endpoints": []})

    assert plan.prepared_tests == 0
    assert plan.unresolved_tests == 1
    assert plan.targets[0].route is None
    assert plan.targets[0].http_method is None
    assert [issue.code for issue in plan.issues] == [
        "route_unresolved",
        "http_method_unresolved",
        "expected_status_unresolved",
    ]


def test_preparation_reports_unresolved_status_code() -> None:
    suite = [_case("TC-1", {"symbol": "list_projects"})]
    stage3 = {"api_endpoints": [{
        "route": "/projects",
        "method": "GET",
        "handler": "list_projects",
    }]}

    plan = RuntimePreparationService().prepare(suite, stage3)

    assert [issue.code for issue in plan.issues] == [
        "expected_status_unresolved"
    ]


def test_preparation_reports_unresolved_payload() -> None:
    suite = [_case("TC-1", {"symbol": "create_project"})]
    stage3 = {
        "api_endpoints": [{
            "route": "/projects",
            "method": "POST",
            "handler": "create_project",
            "expected_http_status": 201,
            "request_type": "ProjectCreate",
        }],
        "data_models": [{"name": "ProjectCreate", "fields": ["name"]}],
    }

    plan = RuntimePreparationService().prepare(suite, stage3)

    assert [issue.code for issue in plan.issues] == [
        "request_payload_unresolved"
    ]


def test_preparation_reports_unresolved_path_parameters() -> None:
    suite = [_case("TC-1", {"symbol": "get_project"})]
    stage3 = {"api_endpoints": [{
        "route": "/projects/{project_id}",
        "method": "GET",
        "handler": "get_project",
        "expected_http_status": 200,
    }]}

    plan = RuntimePreparationService().prepare(suite, stage3)

    assert [issue.code for issue in plan.issues] == [
        "path_parameters_unresolved"
    ]
    assert "project_id" in plan.issues[0].message


def test_preparation_consumes_enriched_stage3_schema_metadata() -> None:
    suite = [_case("TC-1", {"route": "/projects", "symbol": "create"})]
    stage3 = {
        "api_endpoints": [{
            "route": "/projects",
            "method": "POST",
            "handler": "create",
            "request_model": "ProjectCreate",
            "response_model": "ProjectResponse",
            "success_status_codes": [201],
            "error_status_codes": [],
            "exception_status_mappings": [],
        }],
        "pydantic_schemas": [
            {
                "name": "ProjectCreate",
                "file": "schemas.py",
                "fields": [
                    {
                        "name": "name", "type": "str", "required": True,
                        "optional": False, "has_default": False,
                        "default": None, "examples": ["Documented project"],
                    },
                    {
                        "name": "active", "type": "bool", "required": False,
                        "optional": False, "has_default": True,
                        "default": True, "examples": [],
                    },
                ],
                "examples": [],
            },
            {
                "name": "ProjectResponse",
                "file": "schemas.py",
                "fields": [],
                "examples": [{"name": "Documented project", "active": True}],
            },
        ],
    }

    plan = RuntimePreparationService().prepare(suite, stage3)

    target = plan.targets[0]
    assert target.executable is True
    assert target.expected_http_status == 201
    assert target.request_payload == {
        "name": "Documented project", "active": True
    }
    assert target.expected_response == {
        "name": "Documented project", "active": True
    }
    assert target.issues == []


def test_preparation_uses_matching_exception_status_and_explicit_route() -> None:
    case = _case("TC-1", {
        "route": "/login",
        "symbol": "login_user",
        "api_routes": [
            {"route": "/register", "method": "POST", "handler": "register"},
            {"route": "/login", "method": "POST", "handler": "login"},
        ],
    })
    case.update({
        "category": "negative",
        "title": "Reject unknown login",
        "expected_results": ["InvalidCredentialsException is raised"],
    })
    stage3 = {
        "api_endpoints": [
            {
                "route": "/register", "method": "POST",
                "handler": "register", "success_status_codes": [201],
            },
            {
                "route": "/login",
                "method": "POST",
                "handler": "login",
                "request_model": "LoginRequest",
                "response_model": "TokenResponse",
                "success_status_codes": [],
                "error_status_codes": [401],
                "exception_status_mappings": [{
                    "exception": "InvalidCredentialsException",
                    "status_code": 401,
                }],
            },
        ],
        "pydantic_schemas": [{
            "name": "LoginRequest",
            "file": "schemas.py",
            "fields": [],
            "examples": [{
                "email": "explicit@example.com",
                "password": "explicit-password",
            }],
        }],
    }

    plan = RuntimePreparationService().prepare([case], stage3)

    target = plan.targets[0]
    assert target.route == "/login"
    assert target.expected_http_status == 401
    assert target.request_payload == {
        "email": "explicit@example.com",
        "password": "explicit-password",
    }
    assert target.expected_response is None
    assert target.executable is True


def test_endpoint_selection_prefers_explicit_route_over_multiple_candidates() -> None:
    trace = {
        "route": "/login",
        "method": "POST",
        "symbol": "login_user",
        "api_routes": [
            {"route": "/register", "method": "POST", "handler": "register"},
            {"route": "/login", "method": "POST", "handler": "login"},
            {
                "route": "/accounts/{user_id}",
                "method": "POST",
                "handler": "create_account",
            },
        ],
    }
    endpoints = [
        {"route": "/register", "method": "POST", "handler": "register"},
        {"route": "/login", "method": "POST", "handler": "login"},
        {
            "route": "/accounts/{user_id}",
            "method": "POST",
            "handler": "create_account",
        },
    ]

    endpoint = RuntimePreparationService._exact_endpoint(trace, endpoints)

    assert endpoint is not None
    assert endpoint["route"] == "/login"


def test_endpoint_selection_uses_exact_symbol_before_candidate_routes() -> None:
    trace = {
        "symbol": "login",
        "api_routes": [
            {"route": "/register", "method": "POST", "handler": "register"},
            {"route": "/login", "method": "POST", "handler": "login"},
        ],
    }
    endpoints = [
        {"route": "/register", "method": "POST", "handler": "register"},
        {"route": "/login", "method": "POST", "handler": "login"},
    ]

    endpoint = RuntimePreparationService._exact_endpoint(trace, endpoints)

    assert endpoint is not None
    assert endpoint["route"] == "/login"


def test_endpoint_selection_preserves_candidate_route_order() -> None:
    trace = {
        "api_routes": [
            {"route": "/login", "method": "POST"},
            {"route": "/register", "method": "POST"},
        ],
    }
    endpoints = [
        {"route": "/register", "method": "POST", "handler": "register"},
        {"route": "/login", "method": "POST", "handler": "login"},
    ]

    endpoint = RuntimePreparationService._exact_endpoint(trace, endpoints)

    assert endpoint is not None
    assert endpoint["route"] == "/login"


def test_preparation_rejects_incomplete_structured_request_schema() -> None:
    suite = [_case("TC-1", {"route": "/projects", "symbol": "create"})]
    stage3 = {
        "api_endpoints": [{
            "route": "/projects",
            "method": "POST",
            "handler": "create",
            "request_model": "ProjectCreate",
            "success_status_codes": [201],
        }],
        "pydantic_schemas": [{
            "name": "ProjectCreate",
            "file": "schemas.py",
            "fields": [{
                "name": "name", "type": "str", "required": True,
                "optional": False, "has_default": False,
                "default": None, "examples": [],
            }],
            "examples": [],
        }],
    }

    plan = RuntimePreparationService().prepare(suite, stage3)

    assert plan.targets[0].request_payload is None
    assert plan.targets[0].expected_http_status == 201
    assert [issue.code for issue in plan.issues] == [
        "request_payload_unresolved"
    ]
