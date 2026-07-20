"""Transport schemas for Stage 3 code understanding."""

import uuid

from pydantic import BaseModel

from app.agents.code_understanding.agent import CodeUnderstandingResult
from app.database.models.code_understanding import CodeUnderstandingStatus


class CodeUnderstandingRequest(BaseModel):
    dependency_run_id: uuid.UUID


class CodeUnderstandingResponse(BaseModel):
    run_id: uuid.UUID
    status: CodeUnderstandingStatus
    result: CodeUnderstandingResult | None = None

    model_config = {"from_attributes": True}
