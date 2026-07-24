"""Stage 3 agent for producing structured code-understanding results."""

from __future__ import annotations

import ast
import json
import logging
import re
import uuid
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.prompts.code_understanding import SYSTEM_PROMPT, build_user_prompt
from app.schemas.test_case import TestGenerationResult
from app.schemas.test_verification import TestVerificationResult
from app.schemas.test_quality import QualityEvaluation, QualityLoopResult
from app.schemas.runtime_preparation import RuntimeExecutionPlan

logger = logging.getLogger(__name__)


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
    handler: str | None = None
    file: str
    request_type: str | None = None
    response_type: str | None = None
    request_model: str | None = None
    response_model: str | None = None
    success_status_codes: list[int] = Field(default_factory=list)
    error_status_codes: list[int] = Field(default_factory=list)
    exception_status_mappings: list["ExceptionStatusMapping"] = Field(
        default_factory=list
    )
    authentication: str | None = None
    side_effects: list[str] = Field(default_factory=list)


class ExceptionStatusMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exception: str
    status_code: int


class PydanticFieldDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    type: str
    required: bool
    optional: bool = False
    has_default: bool = False
    default: Any | None = None
    examples: list[Any] = Field(default_factory=list)


class PydanticSchemaDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    file: str
    fields: list[PydanticFieldDescription] = Field(default_factory=list)
    examples: list[Any] = Field(default_factory=list)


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
    branches: list[str] = Field(
        default_factory=list,
        description="Conditional outcomes that require independent test coverage",
    )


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
    pydantic_schemas: list[PydanticSchemaDescription] = Field(
        default_factory=list
    )
    business_rules: list[BusinessRuleDescription] = Field(default_factory=list)
    execution_flows: list[ExecutionFlowDescription] = Field(default_factory=list)
    external_dependencies: list[str] = Field(default_factory=list)
    test_targets: list[TestTargetDescription] = Field(default_factory=list)
    ambiguities: list[AmbiguityDescription] = Field(default_factory=list)
    analyzed_files: list[AnalyzedFileDescription] = Field(default_factory=list)


class ProviderSemanticFlow(BaseModel):
    """Path-free semantic flow reasoning returned by the provider."""

    model_config = ConfigDict(extra="forbid")

    name: str
    steps: list[str] = Field(default_factory=list)


class ProviderSemanticAmbiguity(BaseModel):
    """Uncertainty that cannot be established by syntax alone."""

    model_config = ConfigDict(extra="forbid")

    description: str
    reason: str


class ProviderCodeUnderstandingResult(BaseModel):
    """Internal provider contract excluding deterministic Stage 3 metadata."""

    model_config = ConfigDict(extra="forbid")

    project_summary: str
    architecture: str
    business_rules: list[str] = Field(default_factory=list)
    execution_flows: list[ProviderSemanticFlow] = Field(default_factory=list)
    ambiguities: list[ProviderSemanticAmbiguity] = Field(default_factory=list)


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


class CodeUnderstandingWithRuntimePreparationResult(
    CodeUnderstandingWithOptimizationResult
):
    """Stage 3-6 artifacts enriched by the runtime-preparation plan."""

    runtime_execution_plan: RuntimeExecutionPlan


class StructuredOutputClient(Protocol):
    """Provider-neutral boundary implemented by the configured LLM client."""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
        max_completion_tokens: int | None = None,
        context: object | None = None,
        max_file_characters: int = 2500,
        max_total_characters: int = 10000,
    ) -> BaseModel: ...


class CodeUnderstandingAgent:
    """Invoke an injected LLM client and validate its structured result."""

    def __init__(self, client: StructuredOutputClient) -> None:
        self._client = client

    def analyze(
        self,
        context: CodeUnderstandingContext,
        *,
        max_file_characters: int = 2500,
        max_total_characters: int = 10000,
    ) -> CodeUnderstandingResult:
        _, enriched = self.analyze_with_artifacts(
            context,
            max_file_characters=max_file_characters,
            max_total_characters=max_total_characters,
        )
        return enriched

    def analyze_with_artifacts(
        self,
        context: CodeUnderstandingContext,
        *,
        max_file_characters: int = 2500,
        max_total_characters: int = 10000,
    ) -> tuple[dict[str, Any], CodeUnderstandingResult]:
        """Return the successful lean provider payload and enriched artifact."""
        response = self._client.generate_structured(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_user_prompt(context.model_dump(mode="json")),
            response_model=ProviderCodeUnderstandingResult,
            context=context,
            max_file_characters=max_file_characters,
            max_total_characters=max_total_characters,
        )
        provider_result = self._provider_result(response)
        provider_payload = provider_result.model_dump(mode="json")
        enriched = self._enrich_provider_result(provider_result, context)
        provider_size = self._serialized_size(provider_payload)
        enriched_size = self._serialized_size(
            enriched.model_dump(mode="json")
        )
        provider_tokens = max(1, (provider_size + 3) // 4)
        enriched_tokens = max(1, (enriched_size + 3) // 4)
        logger.info(
            "Stage 3 structured output sizes provider_response_chars=%d "
            "final_enriched_response_chars=%d enrichment_delta_chars=%d "
            "provider_response_tokens=%d enriched_response_tokens=%d",
            provider_size,
            enriched_size,
            enriched_size - provider_size,
            provider_tokens,
            enriched_tokens,
        )
        return provider_payload, enriched

    @staticmethod
    def _provider_result(response: BaseModel | Any) -> ProviderCodeUnderstandingResult:
        """Normalize legacy injected external models into the lean contract."""
        payload = (
            response.model_dump(mode="json")
            if isinstance(response, BaseModel)
            else response
        )
        if not isinstance(payload, dict):
            return ProviderCodeUnderstandingResult.model_validate(payload)
        allowed = ProviderCodeUnderstandingResult.model_fields
        lean = {key: value for key, value in payload.items() if key in allowed}
        if "business_rules" in lean:
            lean["business_rules"] = [
                item if isinstance(item, str) else item.get("description", "")
                for item in lean["business_rules"]
                if isinstance(item, (str, dict))
            ]
        if "execution_flows" in lean:
            lean["execution_flows"] = [
                {"name": item.get("name", "Flow"), "steps": item.get("steps", [])}
                for item in lean["execution_flows"]
                if isinstance(item, dict)
            ]
        if "ambiguities" in lean:
            lean["ambiguities"] = [
                {
                    "description": item.get("description", ""),
                    "reason": item.get("reason", "Not established by source"),
                }
                for item in lean["ambiguities"]
                if isinstance(item, dict)
            ]
        return ProviderCodeUnderstandingResult.model_validate(lean)

    @staticmethod
    def _serialized_size(value: Any) -> int:
        return len(json.dumps(
            value, ensure_ascii=False, separators=(",", ":")
        ))

    @classmethod
    def _enrich_provider_result(
        cls,
        provider: ProviderCodeUnderstandingResult,
        context: CodeUnderstandingContext,
    ) -> CodeUnderstandingResult:
        endpoints = [
            ApiEndpointDescription(
                method=method,
                route=route,
                handler=handler,
                file=file,
                request_type=fact["request_model"],
                response_type=fact["response_model"],
                request_model=fact["request_model"],
                response_model=fact["response_model"],
                success_status_codes=fact["success_status_codes"],
                error_status_codes=fact["error_status_codes"],
                exception_status_mappings=fact["exception_status_mappings"],
            )
            for (method, route, handler, file), fact
            in cls._source_endpoints(context).items()
        ]
        parsed = cls._parsed_sources(context)
        analyzed_files = [
            AnalyzedFileDescription(
                path=source.path,
                purpose=(
                    "Application entrypoint"
                    if source.is_entry_point else "Source module"
                ),
                key_symbols=list(dict.fromkeys([
                    *source.classes, *source.functions,
                ])),
            )
            for source in context.files
        ]
        components = [
            ArchitectureComponent(
                name=source.path,
                responsibility=(
                    "Application entrypoint"
                    if source.is_entry_point else "Source module"
                ),
                files=[source.path],
                dependencies=list(dict.fromkeys(source.imports)),
            )
            for source in context.files
        ]
        entrypoints = [
            EntrypointDescription(
                path=source.path,
                symbol=(source.functions[0] if source.functions else None),
                purpose="Application entrypoint",
            )
            for source in context.files if source.is_entry_point
        ]
        endpoint_entries = {
            (item.file, item.handler) for item in endpoints if item.handler
        }
        for file, symbol in sorted(endpoint_entries):
            if not any(
                item.path == file and item.symbol == symbol
                for item in entrypoints
            ):
                entrypoints.append(EntrypointDescription(
                    path=file, symbol=symbol, purpose="API endpoint",
                ))
        data_models = cls._data_models(parsed)
        targets = cls._deterministic_test_targets(parsed)
        base = CodeUnderstandingResult(
            project_summary=provider.project_summary,
            architecture=provider.architecture,
            components=components,
            entrypoints=entrypoints,
            api_endpoints=endpoints,
            data_models=data_models,
            pydantic_schemas=cls._pydantic_schemas(context),
            business_rules=[
                BusinessRuleDescription(
                    description=rule,
                    files=cls._matching_files(rule, context),
                )
                for rule in provider.business_rules
            ],
            execution_flows=[
                ExecutionFlowDescription(
                    name=flow.name,
                    entrypoint=(
                        entrypoints[0].symbol or entrypoints[0].path
                        if entrypoints else ""
                    ),
                    steps=flow.steps,
                    files=list(dict.fromkeys(
                        item.path for item in entrypoints
                    )),
                )
                for flow in provider.execution_flows
            ],
            external_dependencies=list(dict.fromkeys(
                dependency
                for source in context.files
                for dependency in source.imports
            )),
            test_targets=targets,
            ambiguities=[
                AmbiguityDescription(
                    description=item.description,
                    reason=item.reason,
                    files=cls._matching_files(item.description, context),
                )
                for item in provider.ambiguities
            ],
            analyzed_files=analyzed_files,
        )
        return base.model_copy(update={
            "test_targets": cls._enrich_test_targets(base, context)
        })

    @staticmethod
    def _parsed_sources(
        context: CodeUnderstandingContext,
    ) -> list[tuple[SourceFileContext, ast.Module]]:
        parsed = []
        for source in context.files:
            if source.language.casefold() != "python" and not source.path.endswith(".py"):
                continue
            try:
                parsed.append((source, ast.parse(source.content)))
            except SyntaxError:
                continue
        return parsed

    @staticmethod
    def _matching_files(
        description: str, context: CodeUnderstandingContext
    ) -> list[str]:
        tokens = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", description.casefold()))
        matches = [
            source.path for source in context.files
            if tokens.intersection(re.findall(
                r"[A-Za-z_][A-Za-z0-9_]{2,}", source.content.casefold()
            ))
        ]
        return matches or [source.path for source in context.files]

    @classmethod
    def _data_models(
        cls, parsed: list[tuple[SourceFileContext, ast.Module]]
    ) -> list[DataModelDescription]:
        return [
            DataModelDescription(
                name=node.name,
                file=source.path,
                fields=[
                    item.target.id
                    for item in node.body
                    if isinstance(item, ast.AnnAssign)
                    and isinstance(item.target, ast.Name)
                ],
            )
            for source, tree in parsed
            for node in tree.body
            if isinstance(node, ast.ClassDef)
        ]

    @classmethod
    def _deterministic_test_targets(
        cls, parsed: list[tuple[SourceFileContext, ast.Module]]
    ) -> list[TestTargetDescription]:
        targets = []
        for source, tree in parsed:
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                calls = sorted({
                    name
                    for item in ast.walk(node)
                    if isinstance(item, ast.Call)
                    and (name := cls._call_name(item.func)) is not None
                })
                targets.append(TestTargetDescription(
                    symbol=node.name,
                    file=source.path,
                    behavior=ast.get_docstring(node) or f"Execute {node.name}",
                    dependencies=calls,
                ))
        return targets

    @staticmethod
    def _enrich_test_targets(
        result: CodeUnderstandingResult, context: CodeUnderstandingContext
    ) -> list[TestTargetDescription]:
        facts: dict[tuple[str, str], tuple[list[str], list[str]]] = {}
        for source in context.files:
            if source.language.casefold() != "python" and not source.path.endswith(".py"):
                continue
            try:
                tree = ast.parse(source.content)
            except SyntaxError:
                continue
            for function in (
                node for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            ):
                branches: list[str] = []
                edge_cases: list[str] = []
                for node in ast.walk(function):
                    if isinstance(node, ast.If):
                        condition = ast.unparse(node.test)
                        branches.extend([condition, f"not ({condition})"])
                        if (
                            isinstance(node.test, ast.Compare)
                            and len(node.test.ops) == 1
                            and len(node.test.comparators) == 1
                            and isinstance(node.test.left, ast.Name)
                            and isinstance(node.test.comparators[0], ast.Constant)
                            and isinstance(node.test.comparators[0].value, (int, float))
                        ):
                            name = node.test.left.id
                            value = node.test.comparators[0].value
                            branches.extend([
                                f"{name} < {value}", f"{name} == {value}",
                                f"{name} > {value}",
                            ])
                    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                        edge_cases.append(
                            f"missing key access may raise KeyError: {ast.unparse(node)}"
                        )
                facts[(source.path, function.name)] = (
                    list(dict.fromkeys(branches)), list(dict.fromkeys(edge_cases))
                )
        enriched = []
        for target in result.test_targets:
            branches, edges = facts.get((target.file, target.symbol), ([], []))
            enriched.append(target.model_copy(update={
                "branches": list(dict.fromkeys([*target.branches, *branches])),
                "edge_cases": list(dict.fromkeys([*target.edge_cases, *edges])),
            }))
        return enriched

    @staticmethod
    def _source_endpoints(
        context: CodeUnderstandingContext,
    ) -> dict[tuple[str, str, str, str], dict[str, Any]]:
        result: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        methods = {"get", "post", "put", "patch", "delete", "options", "head"}
        parsed: list[tuple[SourceFileContext, ast.Module]] = []
        for source in context.files:
            if source.language.casefold() != "python" and not source.path.endswith(".py"):
                continue
            try:
                tree = ast.parse(source.content)
            except SyntaxError:
                continue
            parsed.append((source, tree))

        exception_statuses: dict[str, int] = {}
        function_entries: dict[
            str, list[tuple[set[str], list[ExceptionStatusMapping]]]
        ] = {}
        pydantic_names = {
            node.name
            for _, tree in parsed
            for node in tree.body
            if isinstance(node, ast.ClassDef)
            and any(
                CodeUnderstandingAgent._call_name(base) == "BaseModel"
                for base in node.bases
            )
        }
        for _, tree in parsed:
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    status = CodeUnderstandingAgent._exception_status(node)
                    if status is not None:
                        exception_statuses[node.name] = status
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    calls = {
                        CodeUnderstandingAgent._call_name(item.func)
                        for item in ast.walk(node)
                        if isinstance(item, ast.Call)
                    } - {None}
                    mappings = CodeUnderstandingAgent._raised_statuses(
                        node, exception_statuses
                    )
                    function_entries.setdefault(node.name, []).append(
                        (calls, mappings)
                    )
        functions = {
            name: entries[0]
            for name, entries in function_entries.items()
            if len(entries) == 1
        }

        for source, tree in parsed:
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for decorator in node.decorator_list:
                    if not isinstance(decorator, ast.Call) or not decorator.args:
                        continue
                    function = decorator.func
                    method = function.attr.casefold() if isinstance(function, ast.Attribute) else ""
                    route = decorator.args[0]
                    if method in methods and isinstance(route, ast.Constant) and isinstance(route.value, str):
                        success, errors = CodeUnderstandingAgent._decorator_statuses(
                            decorator
                        )
                        mappings = CodeUnderstandingAgent._transitive_mappings(
                            node.name, functions
                        )
                        errors.update(item.status_code for item in mappings)
                        request_model = CodeUnderstandingAgent._request_model(
                            node, pydantic_names
                        )
                        response_model = CodeUnderstandingAgent._keyword_type(
                            decorator, "response_model"
                        )
                        result[(
                            method.upper(), route.value, node.name, source.path
                        )] = {
                            "request_model": request_model,
                            "response_model": response_model,
                            "success_status_codes": sorted(success),
                            "error_status_codes": sorted(errors),
                            "exception_status_mappings": mappings,
                        }
        return result

    @staticmethod
    def _status_value(node: ast.AST | None) -> int | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value if 100 <= node.value <= 599 else None
        name = ast.unparse(node) if node is not None else ""
        match = re.search(r"(?:^|\.)HTTP_(\d{3})(?:_|$)", name)
        return int(match.group(1)) if match else None

    @classmethod
    def _decorator_statuses(
        cls, decorator: ast.Call
    ) -> tuple[set[int], set[int]]:
        success: set[int] = set()
        errors: set[int] = set()
        for keyword in decorator.keywords:
            if keyword.arg == "status_code":
                status = cls._status_value(keyword.value)
                if status is not None:
                    (errors if status >= 400 else success).add(status)
            elif keyword.arg == "responses" and isinstance(keyword.value, ast.Dict):
                for key in keyword.value.keys:
                    status = cls._status_value(key)
                    if status is not None:
                        (errors if status >= 400 else success).add(status)
        return success, errors

    @classmethod
    def _exception_status(cls, node: ast.ClassDef) -> int | None:
        for item in ast.walk(node):
            if not isinstance(item, ast.Call):
                continue
            for keyword in item.keywords:
                if keyword.arg == "status_code":
                    status = cls._status_value(keyword.value)
                    if status is not None:
                        return status
        return None

    @classmethod
    def _raised_statuses(
        cls, node: ast.FunctionDef | ast.AsyncFunctionDef,
        exception_statuses: dict[str, int],
    ) -> list[ExceptionStatusMapping]:
        mappings: dict[tuple[str, int], ExceptionStatusMapping] = {}
        for item in ast.walk(node):
            if not isinstance(item, ast.Raise) or item.exc is None:
                continue
            call = item.exc if isinstance(item.exc, ast.Call) else None
            name = cls._call_name(call.func) if call else cls._call_name(item.exc)
            if name in exception_statuses:
                status = exception_statuses[name]
                mappings[(name, status)] = ExceptionStatusMapping(
                    exception=name, status_code=status
                )
            if call and name == "HTTPException":
                status = next(
                    (
                        cls._status_value(keyword.value)
                        for keyword in call.keywords
                        if keyword.arg == "status_code"
                    ),
                    None,
                )
                if status is not None:
                    mappings[(name, status)] = ExceptionStatusMapping(
                        exception=name, status_code=status
                    )
        return list(mappings.values())

    @staticmethod
    def _call_name(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return None

    @classmethod
    def _transitive_mappings(
        cls,
        function_name: str,
        functions: dict[str, tuple[set[str], list[ExceptionStatusMapping]]],
    ) -> list[ExceptionStatusMapping]:
        pending, visited = [function_name], set()
        mappings: dict[tuple[str, int], ExceptionStatusMapping] = {}
        while pending:
            current = pending.pop()
            if current in visited or current not in functions:
                continue
            visited.add(current)
            calls, direct = functions[current]
            mappings.update(
                ((item.exception, item.status_code), item)
                for item in direct
            )
            pending.extend(sorted(calls - visited))
        return [
            mappings[key] for key in sorted(mappings)
        ]

    @staticmethod
    def _keyword_type(call: ast.Call, name: str) -> str | None:
        for keyword in call.keywords:
            if keyword.arg == name:
                return ast.unparse(keyword.value)
        return None

    @staticmethod
    def _request_model(
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        pydantic_names: set[str],
    ) -> str | None:
        arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        for argument in arguments:
            if argument.annotation is None:
                continue
            annotation = ast.unparse(argument.annotation)
            matches = [
                name for name in sorted(pydantic_names)
                if re.search(rf"\b{re.escape(name)}\b", annotation)
            ]
            if len(matches) == 1:
                return matches[0]
        return None

    @classmethod
    def _pydantic_schemas(
        cls, context: CodeUnderstandingContext
    ) -> list[PydanticSchemaDescription]:
        schemas = []
        for source in context.files:
            if source.language.casefold() != "python" and not source.path.endswith(".py"):
                continue
            try:
                tree = ast.parse(source.content)
            except SyntaxError:
                continue
            for node in tree.body:
                if not isinstance(node, ast.ClassDef) or not any(
                    cls._call_name(base) == "BaseModel" for base in node.bases
                ):
                    continue
                fields = []
                for item in node.body:
                    if not isinstance(item, ast.AnnAssign) or not isinstance(
                        item.target, ast.Name
                    ):
                        continue
                    has_default, default, examples = cls._field_metadata(item.value)
                    annotation = ast.unparse(item.annotation)
                    optional = (
                        "Optional[" in annotation
                        or re.search(r"(?:^|\s)\|\s*None(?:\s|$)", annotation)
                        is not None
                        or (has_default and default is None)
                    )
                    fields.append(PydanticFieldDescription(
                        name=item.target.id,
                        type=annotation,
                        required=not has_default,
                        optional=optional,
                        has_default=has_default,
                        default=default,
                        examples=examples,
                    ))
                schemas.append(PydanticSchemaDescription(
                    name=node.name,
                    file=source.path,
                    fields=fields,
                    examples=cls._schema_examples(node),
                ))
        return schemas

    @classmethod
    def _field_metadata(
        cls, value: ast.AST | None
    ) -> tuple[bool, Any | None, list[Any]]:
        if value is None:
            return False, None, []
        if isinstance(value, ast.Call) and cls._call_name(value.func) == "Field":
            default_node = value.args[0] if value.args else None
            has_default_factory = False
            examples: list[Any] = []
            for keyword in value.keywords:
                if keyword.arg == "default":
                    default_node = keyword.value
                elif keyword.arg == "default_factory":
                    has_default_factory = True
                elif keyword.arg in {"example", "examples"}:
                    literal = cls._literal(keyword.value)
                    if literal is not None:
                        examples.extend(
                            literal if isinstance(literal, list) else [literal]
                        )
            default = cls._literal(default_node)
            has_default = has_default_factory or (
                default_node is not None and not (
                    isinstance(default_node, ast.Constant)
                    and default_node.value is Ellipsis
                )
            )
            return has_default, default, examples
        return True, cls._literal(value), []

    @staticmethod
    def _literal(node: ast.AST | None) -> Any | None:
        if node is None:
            return None
        try:
            return ast.literal_eval(node)
        except (ValueError, TypeError):
            return None

    @classmethod
    def _schema_examples(cls, node: ast.ClassDef) -> list[Any]:
        examples: list[Any] = []
        for item in node.body:
            if isinstance(item, ast.ClassDef) and item.name == "Config":
                examples.extend(cls._schema_examples(item))
                continue
            if not isinstance(item, ast.Assign):
                continue
            names = {
                target.id for target in item.targets if isinstance(target, ast.Name)
            }
            if not names.intersection({"model_config", "schema_extra"}):
                continue
            literal = cls._literal(item.value)
            if (
                literal is None
                and isinstance(item.value, ast.Call)
                and cls._call_name(item.value.func) == "ConfigDict"
            ):
                literal = {
                    keyword.arg: cls._literal(keyword.value)
                    for keyword in item.value.keywords
                    if keyword.arg is not None
                }
            if not isinstance(literal, dict):
                continue
            extra = literal.get("json_schema_extra", literal)
            if isinstance(extra, dict):
                value = extra.get("examples", extra.get("example"))
                if value is not None:
                    examples.extend(value if isinstance(value, list) else [value])
        return examples
