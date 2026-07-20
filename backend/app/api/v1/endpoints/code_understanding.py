"""Stage 3 code-understanding API."""

import uuid

from fastapi import APIRouter, HTTPException, status
from openai import OpenAIError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.agents.code_understanding.client import StructuredOutputClientError
from app.dependencies.code_understanding import CodeUnderstandingServiceDependency
from app.schemas.code_understanding import (
    CodeUnderstandingRequest,
    CodeUnderstandingResponse,
)
from app.services.code_understanding.code_understanding_service import (
    DependencyRunNotFoundError,
    DependencyRunNotReadyError,
    InvalidSourcePathError,
    ProjectNotFoundError,
)

router = APIRouter(tags=["code-understanding"])


@router.post(
    "/projects/{project_id}/understand",
    response_model=CodeUnderstandingResponse,
    status_code=status.HTTP_201_CREATED,
)
def understand_project(
    project_id: uuid.UUID,
    request: CodeUnderstandingRequest,
    service: CodeUnderstandingServiceDependency,
) -> CodeUnderstandingResponse:
    try:
        run = service.run(project_id, request.dependency_run_id)
    except (ProjectNotFoundError, DependencyRunNotFoundError) as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except (DependencyRunNotReadyError, InvalidSourcePathError) as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    except SQLAlchemyError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Database operation failed",
        ) from error
    except (OpenAIError, StructuredOutputClientError, ValidationError) as error:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Code-understanding provider failed",
        ) from error
    except OSError as error:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Code understanding failed",
        ) from error

    return CodeUnderstandingResponse(
        run_id=run.id,
        status=run.status,
        result=run.result,
    )
