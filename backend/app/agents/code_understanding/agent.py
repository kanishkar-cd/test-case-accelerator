"""Stage 3 agent for producing structured code-understanding results."""

from __future__ import annotations

import uuid
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.prompts.code_understanding import SYSTEM_PROMPT, build_user_prompt
from app.schemas.test_case import TestGenerationResult
from app.schemas.test_verification import TestVerificationResult
from app.schemas.test_quality import QualityEvaluation, QualityLoopResult


class SourceFileContext(BaseModel):
    """Bounded source content and Stage 2 metadata for one project file."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(description="Project-relative source path")
    language: str
    is_entry_point: bool = False
    imports: list[str] = Field(default_factory=list)
    classes: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    content: str
    content_truncated: bool = False


class CodeUnderstandingContext(BaseModel):
    """Validated input assembled from a completed Stage 2 run."""

    model_config = ConfigDict(extra="forbid")

    project_id: uuid.UUID
    dependency_run_id: uuid.UUID
    files: list[SourceFileContext]
    omitted_files: list[str] = Field(default_factory=list)


class ArchitectureComponent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    responsibility: str
    files: list[str]
    dependencies: list[str] = Field(default_factory=list)


class EntrypointDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    symbol: str | None = None
    purpose: str


class ApiEndpointDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: str
    route: str
    handler: str
    file: str
    request_type: str | None = None
    response_type: str | None = None
    authentication: str | None = None
    side_effects: list[str] = Field(default_factory=list)


class DataModelDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    file: str
    fields: list[str] = Field(default_factory=list)
    relationships: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class BusinessRuleDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    files: list[str]
    symbols: list[str] = Field(default_factory=list)


class ExecutionFlowDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    entrypoint: str
    steps: list[str]
    components: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)


class TestTargetDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    file: str
    behavior: str
    dependencies: list[str] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)


class AmbiguityDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    files: list[str] = Field(default_factory=list)
    reason: str


class AnalyzedFileDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    purpose: str
    key_symbols: list[str] = Field(default_factory=list)


class CodeUnderstandingResult(BaseModel):
    """Structured Stage 3 artifact consumed by the Test Generation Agent."""

    model_config = ConfigDict(extra="forbid")

    project_summary: str
    architecture: str
    components: list[ArchitectureComponent] = Field(default_factory=list)
    entrypoints: list[EntrypointDescription] = Field(default_factory=list)
    api_endpoints: list[ApiEndpointDescription] = Field(default_factory=list)
    data_models: list[DataModelDescription] = Field(default_factory=list)
    business_rules: list[BusinessRuleDescription] = Field(default_factory=list)
    execution_flows: list[ExecutionFlowDescription] = Field(default_factory=list)
    external_dependencies: list[str] = Field(default_factory=list)
    test_targets: list[TestTargetDescription] = Field(default_factory=list)
    ambiguities: list[AmbiguityDescription] = Field(default_factory=list)
    analyzed_files: list[AnalyzedFileDescription] = Field(default_factory=list)


class CodeUnderstandingWithTestsResult(CodeUnderstandingResult):
    """Stage 3 artifact enriched by the integrated Stage 4 pipeline."""

    test_generation: TestGenerationResult


class CodeUnderstandingWithVerificationResult(CodeUnderstandingWithTestsResult):
    """Stage 3 and 4 artifacts enriched by optional Stage 5 verification."""

    test_verification: TestVerificationResult


class CodeUnderstandingWithQualityResult(CodeUnderstandingWithVerificationResult):
    """Integrated Stage 3-6 artifact."""

    quality_evaluation: QualityEvaluation


class CodeUnderstandingWithOptimizationResult(CodeUnderstandingWithQualityResult):
    """Integrated artifact including the complete Stage 6 optimization history."""

    quality_optimization: QualityLoopResult


class StructuredOutputClient(Protocol):
    """Provider-neutral boundary implemented by the configured LLM client."""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> BaseModel: ...


class CodeUnderstandingAgent:
    """Invoke an injected LLM client and validate its structured result."""

    def __init__(self, client: StructuredOutputClient) -> None:
        self._client = client

    def analyze(
        self,
        context: CodeUnderstandingContext,
    ) -> CodeUnderstandingResult:
        response = self._client.generate_structured(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_user_prompt(context.model_dump(mode="json")),
            response_model=CodeUnderstandingResult,
        )
        return CodeUnderstandingResult.model_validate(response)
