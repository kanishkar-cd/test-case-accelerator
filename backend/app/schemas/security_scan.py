from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SecurityScanSummary(BaseModel):
    total_findings: int = 0
    by_severity: dict[str, int] = Field(default_factory=dict)
    files_scanned: int = 0
    errors: int = 0
    engine: str = "semgrep"
    duration_ms: int | None = None


class SecurityFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: str
    severity: str
    cwe: list[str]
    owasp: list[str]
    file: str
    line: int
    message: str
    metadata: dict = Field(validation_alias="semgrep_metadata")


class SecurityScanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: uuid.UUID
    project_id: uuid.UUID
    status: str
    progress_percent: int
    summary: SecurityScanSummary | None
    error_message: str | None
    retry_count: int = 0
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    findings: list[SecurityFindingResponse] = Field(default_factory=list)
