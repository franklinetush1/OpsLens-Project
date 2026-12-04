
from datetime import datetime

from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.metrics_investigation_service import (
    MetricRangeInvestigationResult,
    MetricsInvestigationService,
)
from app.services.retrieval_service import KnowledgeRetrievalService
from app.tools.tool_result import ToolExecutionResult


class MetricsToolInput(BaseModel):
    """Validated arguments for historical metrics investigation."""

    model_config = ConfigDict(extra="forbid")

    start: datetime
    end: datetime
    step: str = Field(default="30s", min_length=2, max_length=10)


class KnowledgeSearchToolInput(BaseModel):
    """Validated arguments for knowledge-base retrieval."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=3, max_length=1000)
    limit: int = Field(default=3, ge=1, le=10)


class InvestigationTools:
    """Expose existing investigation services as callable tools."""

    def __init__(
        self,
        metrics_service: MetricsInvestigationService,
        retrieval_service: KnowledgeRetrievalService,
    ) -> None:
        self._metrics_service = metrics_service
        self._retrieval_service = retrieval_service

    def inspect_incident_metrics(
        self,
        arguments: dict[str, object],
    ) -> ToolExecutionResult:
        """Retrieve approved Prometheus metrics for a time range."""

        tool_input = MetricsToolInput.model_validate(arguments)

        if tool_input.end <= tool_input.start:
            raise ValueError(
                "The metrics end time must be later than the start time."
            )

        results: list[MetricRangeInvestigationResult] = (
            self._metrics_service.investigate_range(
                start=tool_input.start,
                end=tool_input.end,
                step=tool_input.step,
            )
        )

        return ToolExecutionResult(
            tool_name="inspect_incident_metrics",
            content={
                "tool": "inspect_incident_metrics",
                "results": jsonable_encoder(results),
            },
            metrics=results,
        )

    def search_knowledge_base(
        self,
        arguments: dict[str, object],
    ) -> ToolExecutionResult:
        """Search runbooks and historical incident knowledge."""

        tool_input = KnowledgeSearchToolInput.model_validate(arguments)

        results: list[RetrievedKnowledgeChunk] = (
            self._retrieval_service.retrieve(
                query=tool_input.query,
                limit=tool_input.limit,
            )
        )

        return ToolExecutionResult(
            tool_name="search_knowledge_base",
            content={
                "tool": "search_knowledge_base",
                "results": jsonable_encoder(results),
            },
            knowledge_chunks=results,
        )
