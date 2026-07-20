"""FastAPI dependency providers for Stage 3."""

from typing import Annotated

from fastapi import Depends
from openai import OpenAI
from sqlalchemy.orm import Session

from app.agents.code_understanding.agent import CodeUnderstandingAgent
from app.agents.code_understanding.client import GroqStructuredOutputClient
from app.core.config import settings
from app.database.repositories.code_understanding_repository import (
    CodeUnderstandingRepository,
)
from app.database.session import get_db_session
from app.dependencies.dependency import DependencyRepositoryDependency
from app.dependencies.project import (
    ProjectRepositoryDependency,
    StorageServiceDependency,
)
from app.services.code_understanding.code_understanding_service import (
    CodeUnderstandingService,
)


def get_code_understanding_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> CodeUnderstandingRepository:
    return CodeUnderstandingRepository(session)


CodeUnderstandingRepositoryDependency = Annotated[
    CodeUnderstandingRepository,
    Depends(get_code_understanding_repository),
]


def get_code_understanding_agent() -> CodeUnderstandingAgent:
    if (
        settings.groq_api_key is None
        or not settings.groq_api_key.get_secret_value().strip()
    ):
        raise RuntimeError("GROQ_API_KEY is required for code understanding")
    provider = GroqStructuredOutputClient(
        client=OpenAI(
            api_key=settings.groq_api_key.get_secret_value(),
            base_url="https://api.groq.com/openai/v1",
        ),
        model=settings.groq_model,
    )
    return CodeUnderstandingAgent(provider)


CodeUnderstandingAgentDependency = Annotated[
    CodeUnderstandingAgent,
    Depends(get_code_understanding_agent),
]


def get_code_understanding_service(
    project_repository: ProjectRepositoryDependency,
    dependency_repository: DependencyRepositoryDependency,
    code_understanding_repository: CodeUnderstandingRepositoryDependency,
    storage_service: StorageServiceDependency,
    agent: CodeUnderstandingAgentDependency,
) -> CodeUnderstandingService:
    return CodeUnderstandingService(
        project_repository=project_repository,
        dependency_repository=dependency_repository,
        code_understanding_repository=code_understanding_repository,
        storage_service=storage_service,
        agent=agent,
        model_name=settings.groq_model,
        max_file_characters=settings.code_understanding_max_file_characters,
        max_total_characters=settings.code_understanding_max_total_characters,
    )


CodeUnderstandingServiceDependency = Annotated[
    CodeUnderstandingService,
    Depends(get_code_understanding_service),
]
