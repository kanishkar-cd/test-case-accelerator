"""FastAPI dependency providers for Stage 3."""

from typing import Annotated

from fastapi import Depends
from openai import OpenAI
from sqlalchemy.orm import Session

from app.agents.code_understanding.agent import CodeUnderstandingAgent
from app.agents.code_understanding.client import (
    GroqStructuredOutputClient,
    ResilientStructuredOutputClient,
)
from app.agents.test_generation.test_generation_agent import TestGenerationAgent
from app.agents.semantic_verification.agent import TestVerificationAgent
from app.agents.quality_evaluation.agent import TestQualityEvaluationAgent
from app.core.config import settings, validate_llm_provider_configuration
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
from app.services.quality_loop_service import QualityLoopService


def get_code_understanding_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> CodeUnderstandingRepository:
    return CodeUnderstandingRepository(session)


CodeUnderstandingRepositoryDependency = Annotated[
    CodeUnderstandingRepository,
    Depends(get_code_understanding_repository),
]


def _get_structured_output_client() -> ResilientStructuredOutputClient:
    validate_llm_provider_configuration(settings)
    if (
        settings.groq_api_key is None
        or not settings.groq_api_key.get_secret_value().strip()
    ):
        raise RuntimeError("GROQ_API_KEY is required")
    primary = GroqStructuredOutputClient(
        client=OpenAI(
            api_key=settings.groq_api_key.get_secret_value(),
            base_url="https://api.groq.com/openai/v1",
            max_retries=0,
        ),
        model=settings.groq_model,
    )
    fallback = None
    if (
        settings.cerebras_api_key is not None
        and settings.cerebras_api_key.get_secret_value().strip()
    ):
        fallback = GroqStructuredOutputClient(
            client=OpenAI(
                api_key=settings.cerebras_api_key.get_secret_value(),
                base_url="https://api.cerebras.ai/v1",
                max_retries=0,
            ),
            model=settings.cerebras_model,
        )
    return ResilientStructuredOutputClient(
        primary,
        fallback,
        primary_name=settings.primary_llm_provider,
        fallback_name=settings.fallback_llm_provider,
        max_attempts=settings.test_verification_max_provider_attempts,
        retry_base_delay=settings.test_verification_retry_base_delay,
        max_retry_delay=settings.test_verification_max_retry_delay,
    )


def get_code_understanding_agent() -> CodeUnderstandingAgent:
    return CodeUnderstandingAgent(_get_structured_output_client())


CodeUnderstandingAgentDependency = Annotated[
    CodeUnderstandingAgent,
    Depends(get_code_understanding_agent),
]


def get_test_generation_agent() -> TestGenerationAgent:
    return TestGenerationAgent(client=_get_structured_output_client())


TestGenerationAgentDependency = Annotated[
    TestGenerationAgent,
    Depends(get_test_generation_agent),
]


def get_test_verification_agent() -> TestVerificationAgent:
    return TestVerificationAgent(
        client=_get_structured_output_client(),
        max_provider_attempts=1,
        retry_base_delay=settings.test_verification_retry_base_delay,
        max_retry_delay=settings.test_verification_max_retry_delay,
        rule_confidence_threshold=settings.test_verification_rule_confidence_threshold,
    )


TestVerificationAgentDependency = Annotated[
    TestVerificationAgent,
    Depends(get_test_verification_agent),
]


def get_test_quality_evaluation_agent() -> TestQualityEvaluationAgent:
    return TestQualityEvaluationAgent(client=_get_structured_output_client())


TestQualityEvaluationAgentDependency = Annotated[
    TestQualityEvaluationAgent,
    Depends(get_test_quality_evaluation_agent),
]


def get_quality_loop_service(
    generator: TestGenerationAgentDependency,
    verifier: TestVerificationAgentDependency,
    evaluator: TestQualityEvaluationAgentDependency,
) -> QualityLoopService:
    return QualityLoopService(
        generator,
        verifier,
        evaluator,
        threshold=settings.test_quality_threshold,
        max_iterations=settings.test_quality_max_iterations,
        minimum_improvement_delta=settings.test_quality_minimum_improvement_delta,
    )


QualityLoopServiceDependency = Annotated[
    QualityLoopService,
    Depends(get_quality_loop_service),
]


def get_code_understanding_service(
    project_repository: ProjectRepositoryDependency,
    dependency_repository: DependencyRepositoryDependency,
    code_understanding_repository: CodeUnderstandingRepositoryDependency,
    storage_service: StorageServiceDependency,
    agent: CodeUnderstandingAgentDependency,
    test_generation_agent: TestGenerationAgentDependency,
    test_verification_agent: TestVerificationAgentDependency,
    quality_evaluation_agent: TestQualityEvaluationAgentDependency,
    quality_loop_service: QualityLoopServiceDependency,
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
        test_generation_agent=test_generation_agent,
        test_verification_agent=test_verification_agent,
        quality_evaluation_agent=quality_evaluation_agent,
        quality_loop_service=quality_loop_service,
        quality_threshold=settings.test_quality_threshold,
    )


CodeUnderstandingServiceDependency = Annotated[
    CodeUnderstandingService,
    Depends(get_code_understanding_service),
]
