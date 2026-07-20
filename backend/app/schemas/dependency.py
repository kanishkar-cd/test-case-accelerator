# backend/app/schemas/dependency.py
"""Pydantic schemas for the Dependency discovery stage.

Only request/response models are defined. Business‑logic fields will be added
later.
"""

from __future__ import annotations

from enum import Enum as PyEnum
from pydantic import BaseModel, Field
from uuid import UUID

from app.schemas.file_metadata import FileMetadata

class AnalysisStatusEnum(str, PyEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DependencyRequest(BaseModel):
    """Request model to trigger a dependency discovery run.

    ``project_id`` is supplied by Stage 1. ``project_path`` is the absolute
    filesystem location of the uploaded backend project.
    """

    project_id: str = Field(..., description="Identifier of the project from Stage 1")
    project_path: str = Field(..., description="Absolute path to the project's root directory")


class DependencyResponse(BaseModel):
    """Response returned after initiating a discovery run.

    ``run_id`` can be used to poll the status/result of the analysis.
    """

    run_id: UUID = Field(..., description="Unique identifier of the discovery run")
    status: AnalysisStatusEnum = Field(..., description="Current status of the run (pending, running, completed, failed)")

    model_config = {"from_attributes": True}


class DependencyRunDetail(DependencyResponse):
    project_id: UUID
    project_path: str
    files: list[FileMetadata]
