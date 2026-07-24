"""Artifacts produced between quality optimization and runtime validation."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RuntimePreparationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: str
    code: str
    message: str


class RuntimeExecutionTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: str
    route: str | None = None
    http_method: str | None = None
    expected_http_status: int | None = None
    path_parameters: dict[str, Any] = Field(default_factory=dict)
    query_parameters: dict[str, Any] = Field(default_factory=dict)
    request_payload: Any | None = None
    expected_response: Any | None = None
    executable: bool = False
    traceability: dict[str, Any] = Field(default_factory=dict)
    issues: list[RuntimePreparationIssue] = Field(default_factory=list)


class RuntimeExecutionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targets: list[RuntimeExecutionTarget]
    issues: list[RuntimePreparationIssue] = Field(default_factory=list)
    total_tests: int = Field(ge=0)
    prepared_tests: int = Field(ge=0)
    unresolved_tests: int = Field(ge=0)
