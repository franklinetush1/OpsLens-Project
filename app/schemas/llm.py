
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class InvestigationObservation(BaseModel):
    """A factual observation linked to its original source."""

    model_config = ConfigDict(extra="forbid")

    observation_id: str = Field(min_length=1)
    observation: str = Field(min_length=1)
    source_type: Literal["log", "metric", "knowledge_document"]
    source_reference: str = Field(min_length=1)


class InvestigationHypothesis(BaseModel):
    """A possible explanation supported by observations."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_observations: list[str] = Field(
        default_factory=list
    )
    limitations: list[str] = Field(default_factory=list)


class LLMInvestigationResponse(BaseModel):
    """Structured output from the OpsLens AI investigator."""

    model_config = ConfigDict(extra="forbid")

    root_cause: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)

    observations: list[InvestigationObservation] = Field(
        default_factory=list
    )
    analysis: list[str] = Field(default_factory=list)
    hypotheses: list[InvestigationHypothesis] = Field(
        default_factory=list
    )

    # Retained temporarily for compatibility with the existing
    # InvestigationResult integration.
    evidence: list[str] = Field(default_factory=list)

    recommendations: list[str] = Field(default_factory=list)
    cited_chunk_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
