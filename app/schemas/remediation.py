
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RemediationDecisionRequest(BaseModel):
    recommendation: str = Field(min_length=5)
    decision: Literal["accepted", "rejected", "modified"]
    modified_recommendation: str | None = None

    @model_validator(mode="after")
    def validate_modified_recommendation(self) -> "RemediationDecisionRequest":
        if self.decision == "modified" and not self.modified_recommendation:
            raise ValueError(
                "A modified recommendation is required for a modified decision"
            )
        if self.decision != "modified" and self.modified_recommendation is not None:
            raise ValueError(
                "A modified recommendation is only valid for a modified decision"
            )
        return self


class RemediationImplementationRequest(BaseModel):
    implementation_notes: str = Field(min_length=5)


class RecoveryThresholds(BaseModel):
    max_p95_latency_seconds: float | None = Field(default=None, ge=0)
    max_http_5xx_rate: float | None = Field(default=None, ge=0)
    max_database_used_connections: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_at_least_one_threshold(self) -> "RecoveryThresholds":
        if all(
            value is None
            for value in (
                self.max_p95_latency_seconds,
                self.max_http_5xx_rate,
                self.max_database_used_connections,
            )
        ):
            raise ValueError("At least one recovery threshold must be supplied")
        return self


class RemediationVerificationRequest(BaseModel):
    thresholds: RecoveryThresholds


class RemediationEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID
    event_type: str
    details: dict[str, object]
    created_at: datetime


class RemediationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    recommendation: str
    decision: str
    modified_recommendation: str | None
    status: str
    decided_by: UUID
    decided_at: datetime
    implementation_notes: str | None
    implemented_by: UUID | None
    implemented_at: datetime | None
    verification_result: dict[str, object] | None
    created_at: datetime
    updated_at: datetime
    events: list[RemediationEventResponse] = Field(default_factory=list)
