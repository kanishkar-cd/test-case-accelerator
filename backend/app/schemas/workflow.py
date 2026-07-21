"""Schemas for end-to-end Stage 1-5 workflows."""

from pydantic import BaseModel, ConfigDict

from app.schemas.code_understanding import CodeUnderstandingResponse
from app.schemas.dependency import DependencyResponse
from app.schemas.project import ProjectResponse


class WorkflowResponse(BaseModel):
    """Artifacts produced by each persisted workflow stage."""

    model_config = ConfigDict(extra="forbid")

    project: ProjectResponse
    dependency: DependencyResponse
    pipeline: CodeUnderstandingResponse
