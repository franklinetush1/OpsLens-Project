from dataclasses import dataclass

from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.metrics_investigation_service import (
    MetricRangeInvestigationResult,
)


@dataclass
class ToolExecutionResult:
    tool_name: str
    content: dict[str, object]
    metrics: list[MetricRangeInvestigationResult] | None = None
    knowledge_chunks: list[RetrievedKnowledgeChunk] | None = None