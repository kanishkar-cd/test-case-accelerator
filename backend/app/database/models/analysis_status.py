# backend/app/database/models/analysis_status.py
"""SQLAlchemy model representing the status of a discovery analysis.

This model can be used to track detailed step‑by‑step progress if needed.
Currently only a minimal placeholder is provided.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, String, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..base import Base

class AnalysisStatus(Base):
    """Table storing the status of a discovery run at a granular level.

    Fields are intentionally minimal; additional step identifiers can be added
    later.
    """

    __tablename__ = "analysis_status"

    id: uuid.UUID = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: uuid.UUID = Column(UUID(as_uuid=True), ForeignKey('dependency_runs.id'), nullable=False)  # FK to DependencyRun.id
    step: String = Column(String, nullable=False)
    status: String = Column(
        Enum("pending", "running", "completed", "failed", name="step_status"),
        default="pending",
        nullable=False,
    )
    created_at: datetime = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: datetime = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationship back to DependencyRun
    run = relationship('DependencyRun', back_populates='statuses')
    def __repr__(self) -> str:
        return f"<AnalysisStatus run_id={self.run_id} step={self.step} status={self.status}>"
