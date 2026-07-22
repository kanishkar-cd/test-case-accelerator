import uuid
from unittest.mock import Mock

from app.agents.code_understanding.agent import (
    CodeUnderstandingAgent,
    CodeUnderstandingContext,
    CodeUnderstandingResult,
    SourceFileContext,
)


def test_code_understanding_removes_endpoints_without_source_decorators() -> None:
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
