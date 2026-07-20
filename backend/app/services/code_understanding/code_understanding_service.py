"""Application service orchestrating Stage 3 code understanding."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.agents.code_understanding.agent import (
    CodeUnderstandingAgent,
    CodeUnderstandingContext,
    SourceFileContext,
)
from app.database.models.code_understanding import CodeUnderstandingRun
from app.database.repositories.code_understanding_repository import (
    CodeUnderstandingRepository,
)
from app.database.repositories.dependency_repository import DependencyRepository
from app.database.repositories.project_repository import ProjectRepository
from app.prompts.code_understanding import PROMPT_VERSION
from app.services.ingestion.storage_service import StorageService


class CodeUnderstandingError(RuntimeError):
    """Base exception for invalid or failed Stage 3 operations."""


class ProjectNotFoundError(CodeUnderstandingError):
    """Raised when the requested Stage 1 project does not exist."""


class DependencyRunNotFoundError(CodeUnderstandingError):
    """Raised when the requested Stage 2 run does not exist."""


class DependencyRunNotReadyError(CodeUnderstandingError):
    """Raised when Stage 2 is incomplete or belongs to another project."""


class InvalidSourcePathError(CodeUnderstandingError):
    """Raised when persisted source metadata escapes managed storage."""


class CodeUnderstandingService:
    """Coordinate Stage 2 input loading, agent execution, and persistence."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        dependency_repository: DependencyRepository,
        code_understanding_repository: CodeUnderstandingRepository,
        storage_service: StorageService,
        agent: CodeUnderstandingAgent,
        model_name: str,
        prompt_version: str = PROMPT_VERSION,
        max_file_characters: int = 2_500,
        max_total_characters: int = 10_000,
    ) -> None:
        if max_file_characters <= 0 or max_total_characters <= 0:
            raise ValueError("Code-understanding context limits must be positive")

        self._project_repository = project_repository
        self._dependency_repository = dependency_repository
        self._code_understanding_repository = code_understanding_repository
        self._storage_service = storage_service
        self._agent = agent
        self._model_name = model_name
        self._prompt_version = prompt_version
        self._max_file_characters = max_file_characters
        self._max_total_characters = max_total_characters

    def run(
        self,
        project_id: uuid.UUID,
        dependency_run_id: uuid.UUID,
    ) -> CodeUnderstandingRun:
        project = self._project_repository.get_by_id(project_id)
        if project is None:
            raise ProjectNotFoundError("Project not found")

        dependency_run = self._dependency_repository.get_by_id(dependency_run_id)
        if dependency_run is None:
            raise DependencyRunNotFoundError("Dependency run not found")
        if dependency_run.project_id != project_id:
            raise DependencyRunNotReadyError(
                "Dependency run does not belong to the requested project"
            )
        if dependency_run.status != "completed":
            raise DependencyRunNotReadyError(
                "Dependency run must be completed before code understanding"
            )

        source_directory = self._resolve_source_directory(
            project_id,
            project.storage_path,
        )
        run = self._code_understanding_repository.create_run(
            project_id=project_id,
            dependency_run_id=dependency_run_id,
            model_name=self._model_name,
            prompt_version=self._prompt_version,
        )

        try:
            self._code_understanding_repository.mark_running(run)
            context = self._build_context(
                project_id=project_id,
                dependency_run_id=dependency_run_id,
                source_directory=source_directory,
                discovered_files=dependency_run.files,
            )
            result = self._agent.analyze(context)
            # ---- Stage 4 integration ----
            from app.agents.test_generation.test_generation_agent import TestGenerationAgent
            test_gen_agent = TestGenerationAgent()
            # Convert Stage 3 result to plain dict for the agent
            stage3_payload = result.model_dump(mode="json")
            stage4_output = test_gen_agent.generate(stage3_payload)
            # Append Stage 4 output to the payload
            stage3_payload["test_generation"] = stage4_output
            return self._code_understanding_repository.complete(
                run,
                stage3_payload,
            )
            # --------------------------------
            # --------------------------------
        except Exception as error:
            self._code_understanding_repository.fail(
                run,
                self._safe_error_message(error),
            )
            raise

    def get_run(
        self,
        run_id: uuid.UUID,
    ) -> CodeUnderstandingRun | None:
        return self._code_understanding_repository.get_by_id(run_id)

    def _resolve_source_directory(
        self,
        project_id: uuid.UUID,
        stored_path: str,
    ) -> Path:
        project_directory = self._storage_service.get_project_directory(project_id)
        if Path(stored_path).resolve() != project_directory:
            raise InvalidSourcePathError(
                "Project storage path does not match managed storage"
            )

        source_directory = (project_directory / "source").resolve()
        if not source_directory.is_dir():
            raise InvalidSourcePathError("Project source directory does not exist")
        return source_directory

    def _build_context(
        self,
        project_id: uuid.UUID,
        dependency_run_id: uuid.UUID,
        source_directory: Path,
        discovered_files: list,
    ) -> CodeUnderstandingContext:
        files: list[SourceFileContext] = []
        omitted_files: list[str] = []
        remaining_characters = self._max_total_characters

        for discovered_file in sorted(
            discovered_files,
            key=lambda item: item.path,
        ):
            file_path = Path(discovered_file.path).resolve()
            if not file_path.is_relative_to(source_directory):
                raise InvalidSourcePathError(
                    "Discovered file is outside managed project storage"
                )
            relative_path = file_path.relative_to(source_directory).as_posix()
            if not file_path.is_file():
                raise InvalidSourcePathError(
                    f"Discovered file does not exist: {relative_path}"
                )
            if remaining_characters == 0:
                omitted_files.append(relative_path)
                continue

            character_limit = min(
                self._max_file_characters,
                remaining_characters,
            )
            content = self._read_bounded(file_path, character_limit)
            content_truncated = len(content) > character_limit
            if content_truncated:
                content = content[:character_limit]
            remaining_characters -= len(content)

            files.append(
                SourceFileContext(
                    path=relative_path,
                    language=discovered_file.language,
                    is_entry_point=discovered_file.is_entry_point,
                    imports=discovered_file.imports or [],
                    classes=discovered_file.classes or [],
                    functions=discovered_file.functions or [],
                    content=content,
                    content_truncated=content_truncated,
                )
            )

        return CodeUnderstandingContext(
            project_id=project_id,
            dependency_run_id=dependency_run_id,
            files=files,
            omitted_files=omitted_files,
        )

    @staticmethod
    def _read_bounded(file_path: Path, character_limit: int) -> str:
        with file_path.open("r", encoding="utf-8", errors="replace") as source_file:
            return source_file.read(character_limit + 1)

    @staticmethod
    def _safe_error_message(error: Exception) -> str:
        message = str(error).strip()
        if isinstance(error, CodeUnderstandingError) and message:
            return message[:2_000]
        return "Code understanding failed"
