"""Schemas for end-to-end Stage 1-5 workflows."""

from pydantic import BaseModel, ConfigDict

from app.schemas.code_understanding import CodeUnderstandingResponse
from app.schemas.dependency import DependencyResponse
from app.schemas.project import ProjectResponse
from app.schemas.security_scan import SecurityScanResponse


class WorkflowResponse(BaseModel):
    """Artifacts produced by each persisted workflow stage."""

    model_config = ConfigDict(extra="forbid")

    project: ProjectResponse
    security_scan: SecurityScanResponse
    dependency: DependencyResponse
    pipeline: CodeUnderstandingResponse
