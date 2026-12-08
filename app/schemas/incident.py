
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class IncidentCreate(BaseModel):
    title: str = Field(min_length=5, max_length=150)
    description: str = Field(min_length=10)
    service_name: str = Field(min_length=2, max_length=100)
    severity: str = Field(pattern="^(low|medium|high|critical)$")
    logs: list[str] = Field(default_factory=list)
    occurred_at: datetime | None = None

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at_timezone(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone.")

        return value


class InvestigationSource(BaseModel):
    source_id: str
    title: str
    document_type: str
    file_path: str
    chunk_id: str
    distance: float = Field(ge=0.0)


class InvestigationObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observation_id: str = Field(min_length=1)
    observation: str = Field(min_length=1)
    source_type: Literal["log", "metric", "knowledge_document"]
    source_reference: str = Field(min_length=1)


class InvestigationHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_observations: list[str] = Field(
        default_factory=list
    )
    limitations: list[str] = Field(default_factory=list)

class InvestigationEvidenceSource(BaseModel):
    """A traceable piece of evidence used during an investigation."""

    model_config = ConfigDict(extra="forbid")

    source_reference: str = Field(min_length=1)
    source_type: Literal["log", "metric", "knowledge_document"]
    content: str = Field(min_length=1)

    # Metric-specific metadata
    metric_name: str | None = None
    metric_description: str | None = None
    value: float | None = None
    timestamp: datetime | None = None
    query: str | None = None

    # Knowledge-document metadata
    source_id: str | None = None
    title: str | None = None
    document_type: str | None = None
    file_path: str | None = None
    chunk_id: str | None = None
    distance: float | None = Field(default=None, ge=0.0)


class InvestigationResult(BaseModel):
    root_cause: str
    confidence: float = Field(ge=0.0, le=1.0)

    # Existing field retained for backward compatibility.
    evidence: list[str] = Field(default_factory=list)

    # New structured reasoning fields.
    observations: list[InvestigationObservation] = Field(
        default_factory=list
    )
    analysis: list[str] = Field(default_factory=list)
    hypotheses: list[InvestigationHypothesis] = Field(
        default_factory=list
    )

    recommendations: list[str] = Field(default_factory=list)
    method: str = "rule_based_baseline"
    sources: list[InvestigationSource] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    evidence_catalogue: list[InvestigationEvidenceSource] = Field(
    default_factory=list
)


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
    occurred_at: datetime | None = None
    created_at: datetime