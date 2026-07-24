import uuid
from unittest.mock import Mock

from app.agents.code_understanding.agent import (
    CodeUnderstandingAgent,
    CodeUnderstandingContext,
    CodeUnderstandingResult,
    ProviderCodeUnderstandingResult,
    SourceFileContext,
)


def test_code_understanding_removes_endpoints_without_source_decorators(
    caplog,
) -> None:
    caplog.set_level("INFO")
    provider = Mock()
    provider.generate_structured.return_value = CodeUnderstandingResult.model_validate({
        "project_summary": "Minimal API",
        "architecture": "Single FastAPI module",
        "api_endpoints": [
            {"method": "GET", "route": "/", "handler": "root", "file": "main.py"},
            {"method": "POST", "route": "/", "handler": None, "file": "main.py"},
            {"method": "PUT", "route": "/", "handler": "update_root", "file": "main.py"},
            {"method": "DELETE", "route": "/", "handler": "delete_root", "file": "main.py"},
        ],
    })
    context = CodeUnderstandingContext(
        project_id=uuid.uuid4(),
        dependency_run_id=uuid.uuid4(),
        files=[SourceFileContext(
            path="main.py", language="python", functions=["root"],
            content='from fastapi import FastAPI\napp = FastAPI()\n\n@app.get("/")\ndef root():\n    return {"ok": True}\n',
        )],
    )

    result = CodeUnderstandingAgent(provider).analyze(context)

    assert [(item.method, item.route, item.handler) for item in result.api_endpoints] == [
        ("GET", "/", "root")
    ]
    request = provider.generate_structured.call_args.kwargs
    assert request["response_model"] is ProviderCodeUnderstandingResult
    assert "provider_response_chars=" in caplog.text
    assert "final_enriched_response_chars=" in caplog.text
    assert "provider_response_tokens=" in caplog.text
    assert "enriched_response_tokens=" in caplog.text


def test_provider_contract_excludes_deterministic_metadata() -> None:
    schema = ProviderCodeUnderstandingResult.model_json_schema()
    assert set(schema["properties"]) == {
        "project_summary",
        "architecture",
        "business_rules",
        "execution_flows",
        "ambiguities",
    }
    serialized = str(schema)
    for field in (
        "analyzed_files", "pydantic_schemas", "request_model",
        "response_model", "success_status_codes", "error_status_codes",
        "exception_status_mappings", "branches", "edge_cases",
        "api_endpoints", "test_targets",
    ):
        assert field not in serialized


def test_enrichment_preserves_external_stage3_contract() -> None:
    provider = Mock()
    provider.generate_structured.return_value = ProviderCodeUnderstandingResult(
        project_summary="Service",
        architecture="Layered",
        business_rules=["Only active accounts can log in"],
    )
    context = CodeUnderstandingContext(
        project_id=uuid.uuid4(),
        dependency_run_id=uuid.uuid4(),
        files=[SourceFileContext(
            path="account.py",
            language="python",
            is_entry_point=True,
            content=(
                "from fastapi import FastAPI\n"
                "app = FastAPI()\n"
                "@app.get('/accounts/{account_id}', status_code=204)\n"
                "def get_account(account_id: int):\n"
                "    if account_id < 1:\n"
                "        raise ValueError('invalid')\n"
            ),
        )],
    )

    result = CodeUnderstandingAgent(provider).analyze(context)

    assert set(result.model_dump()) == set(CodeUnderstandingResult.model_fields)
    assert result.api_endpoints[0].route == "/accounts/{account_id}"
    assert result.api_endpoints[0].success_status_codes == [204]
    assert result.analyzed_files[0].path == "account.py"
    assert result.test_targets[0].symbol == "get_account"
    assert result.test_targets[0].branches


def test_code_understanding_extracts_explicit_http_and_pydantic_metadata() -> None:
    provider = Mock()
    provider.generate_structured.return_value = CodeUnderstandingResult.model_validate({
        "project_summary": "Account API",
        "architecture": "FastAPI",
        "api_endpoints": [{
            "method": "POST",
            "route": "/login",
            "handler": "login",
            "file": "account.py",
        }],
    })
    context = CodeUnderstandingContext(
        project_id=uuid.uuid4(),
        dependency_run_id=uuid.uuid4(),
        files=[SourceFileContext(
            path="account.py",
            language="python",
            content=(
                "from fastapi import FastAPI, HTTPException, status\n"
                "from pydantic import BaseModel, Field\n"
                "app = FastAPI()\n"
                "class LoginRequest(BaseModel):\n"
                "    email: str = Field(example='user@example.com')\n"
                "    password: str\n"
                "    remember_me: bool = False\n"
                "class TokenResponse(BaseModel):\n"
                "    access_token: str\n"
                "    token_type: str = 'bearer'\n"
                "    model_config = {'json_schema_extra': {'example': "
                "{'access_token': 'documented', 'token_type': 'bearer'}}}\n"
                "class InvalidCredentials(HTTPException):\n"
                "    def __init__(self):\n"
                "        super().__init__(status_code=401, detail='invalid')\n"
                "def authenticate(request: LoginRequest):\n"
                "    raise InvalidCredentials()\n"
                "@app.post('/login', response_model=TokenResponse, "
                "status_code=status.HTTP_201_CREATED, responses={409: {}})\n"
                "def login(request: LoginRequest):\n"
                "    return authenticate(request)\n"
            ),
        )],
    )

    result = CodeUnderstandingAgent(provider).analyze(context)

    endpoint = result.api_endpoints[0]
    assert endpoint.request_type == "LoginRequest"
    assert endpoint.request_model == "LoginRequest"
    assert endpoint.response_type == "TokenResponse"
    assert endpoint.response_model == "TokenResponse"
    assert endpoint.success_status_codes == [201]
    assert endpoint.error_status_codes == [401, 409]
    assert [
        item.model_dump() for item in endpoint.exception_status_mappings
    ] == [{"exception": "InvalidCredentials", "status_code": 401}]

    schemas = {item.name: item for item in result.pydantic_schemas}
    request_fields = {
        item.name: item for item in schemas["LoginRequest"].fields
    }
    assert request_fields["email"].type == "str"
    assert request_fields["email"].required is True
    assert request_fields["email"].examples == ["user@example.com"]
    assert request_fields["password"].required is True
    assert request_fields["remember_me"].has_default is True
    assert request_fields["remember_me"].default is False
    assert request_fields["remember_me"].required is False
    assert schemas["TokenResponse"].examples == [{
        "access_token": "documented",
        "token_type": "bearer",
    }]


def test_code_understanding_does_not_infer_runtime_values() -> None:
    provider = Mock()
    provider.generate_structured.return_value = CodeUnderstandingResult.model_validate({
        "project_summary": "Minimal API",
        "architecture": "FastAPI",
        "api_endpoints": [{
            "method": "POST",
            "route": "/items",
            "handler": "create_item",
            "file": "main.py",
        }],
    })
    context = CodeUnderstandingContext(
        project_id=uuid.uuid4(),
        dependency_run_id=uuid.uuid4(),
        files=[SourceFileContext(
            path="main.py",
            language="python",
            content=(
                "from fastapi import FastAPI\n"
                "from pydantic import BaseModel\n"
                "app = FastAPI()\n"
                "class ItemRequest(BaseModel):\n"
                "    name: str\n"
                "@app.post('/items')\n"
                "def create_item(request: ItemRequest):\n"
                "    return {'name': request.name}\n"
            ),
        )],
    )

    result = CodeUnderstandingAgent(provider).analyze(context)

    endpoint = result.api_endpoints[0]
    assert endpoint.success_status_codes == []
    assert endpoint.error_status_codes == []
    assert endpoint.exception_status_mappings == []
    field = result.pydantic_schemas[0].fields[0]
    assert field.required is True
    assert field.has_default is False
    assert field.default is None
    assert field.examples == []
