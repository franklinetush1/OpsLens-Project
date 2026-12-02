
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    title: str = Field(min_length=5, max_length=150)
    description: str = Field(min_length=10)
    service_name: str = Field(min_length=2, max_length=100)
    severity: str = Field(pattern="^(low|medium|high|critical)$")
    logs: list[str] = Field(default_factory=list)

class InvestigationSource(BaseModel):
    source_id: str
    title: str
    document_type: str
    file_path: str
    chunk_id: str
    distance: float = Field(ge=0.0)

class InvestigationResult(BaseModel):
    root_cause: str
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str]
    recommendations: list[str]
    method: str = "rule_based_baseline"
    sources: list[InvestigationSource] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str
    service_name: str
    severity: str
    logs: list[str]
    status: str
    investigation_result: InvestigationResult | None = None
    created_at: datetime
