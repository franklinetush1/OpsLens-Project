
from datetime import datetime, timezone
from typing import cast
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.metrics_investigation_service import (
    MetricRangeInvestigationResult,
    MetricsInvestigationService,
)
from app.services.retrieval_service import KnowledgeRetrievalService
from app.tools.investigation_tools import (
    InvestigationTools,
    KnowledgeSearchToolInput,
    MetricsToolInput,
)
from app.tools.tool_registry import InvestigationToolRegistry
from app.tools.tool_result import ToolExecutionResult


def create_test_tools() -> tuple[
    InvestigationTools,
    Mock,
    Mock,
]:
    """Create investigation tools with isolated service mocks."""

    metrics_service = Mock(spec=MetricsInvestigationService)
    retrieval_service = Mock(spec=KnowledgeRetrievalService)

    investigation_tools = InvestigationTools(
        metrics_service=cast(
            MetricsInvestigationService,
            metrics_service,
        ),
        retrieval_service=cast(
            KnowledgeRetrievalService,
            retrieval_service,
        ),
    )

    return investigation_tools, metrics_service, retrieval_service


def create_metric_result() -> MetricRangeInvestigationResult:
    """Create a representative historical metric result."""

    start = datetime(
        2026, 12, 3, 18, 15, tzinfo=timezone.utc
    )
    end = datetime(
        2026, 12, 3, 18, 45, tzinfo=timezone.utc
    )

    return {
        "name": "database_used_connections",
        "description": "Number of database connections currently in use.",
        "observations": [
            {
                "query": 'sum(db_client_connections_usage{state="used"})',
                "metric": {"service_name": "payment-service"},
                "samples": [
                    {
                        "value": 18.0,
                        "timestamp": datetime(
                            2026, 12, 3, 18, 15,
                            tzinfo=timezone.utc,
                        ),
                    },
                    {
                        "value": 25.0,
                        "timestamp": datetime(
                            2026, 12, 3, 18, 30,
                            tzinfo=timezone.utc,
                        ),
                    },
                ],
            }
        ],
        "error": None,
        "start": start,
        "end": end,
        "step": "30s",
    }


def create_knowledge_chunk() -> RetrievedKnowledgeChunk:
    """Create a representative retrieved knowledge chunk."""

    return RetrievedKnowledgeChunk(
        chunk_id="chunk-001",
        source_id="runbook-001",
        title="Database connection pool troubleshooting",
        document_type="runbook",
        service="payment-service",
        category="database",
        content="Check active and idle database connections.",
        file_path="knowledge/runbooks/db-pool.md",
        chunk_index=0,
        distance=0.12,
    )


def test_metrics_input_rejects_extra_arguments() -> None:
    with pytest.raises(ValidationError):
        MetricsToolInput.model_validate(
            {
                "start": "2026-12-03T18:15:00Z",
                "end": "2026-12-03T18:45:00Z",
                "promql": "up",
            }
        )


def test_metrics_tool_rejects_invalid_time_range() -> None:
    investigation_tools, metrics_service, _ = create_test_tools()

    with pytest.raises(
        ValueError,
        match="end time must be later",
    ):
        investigation_tools.inspect_incident_metrics(
            {
                "start": "2026-12-03T18:45:00Z",
                "end": "2026-12-03T18:15:00Z",
            }
        )

    metrics_service.investigate_range.assert_not_called()


def test_knowledge_search_rejects_empty_query() -> None:
    with pytest.raises(ValidationError):
        KnowledgeSearchToolInput.model_validate(
            {"query": ""}
        )


def test_knowledge_search_rejects_excessive_limit() -> None:
    with pytest.raises(ValidationError):
        KnowledgeSearchToolInput.model_validate(
            {
                "query": "database connection pool",
                "limit": 100,
            }
        )


def test_metrics_tool_returns_typed_evidence() -> None:
    investigation_tools, metrics_service, _ = create_test_tools()
    metric_result = create_metric_result()

    metrics_service.investigate_range.return_value = [
        metric_result
    ]

    result = investigation_tools.inspect_incident_metrics(
        {
            "start": "2026-12-03T18:15:00Z",
            "end": "2026-12-03T18:45:00Z",
            "step": "30s",
        }
    )

    assert isinstance(result, ToolExecutionResult)
    assert result.tool_name == "inspect_incident_metrics"
    assert result.metrics == [metric_result]
    assert result.knowledge_chunks is None

    assert result.content["tool"] == "inspect_incident_metrics"
    assert len(result.content["results"]) == 1

    metrics_service.investigate_range.assert_called_once_with(
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
        step="30s",
    )


def test_knowledge_tool_returns_typed_evidence() -> None:
    investigation_tools, _, retrieval_service = create_test_tools()
    knowledge_chunk = create_knowledge_chunk()

    retrieval_service.retrieve.return_value = [
        knowledge_chunk
    ]

    result = investigation_tools.search_knowledge_base(
        {
            "query": "database connection pool",
            "limit": 3,
        }
    )

    assert isinstance(result, ToolExecutionResult)
    assert result.tool_name == "search_knowledge_base"
    assert result.knowledge_chunks == [knowledge_chunk]
    assert result.metrics is None

    assert result.content["tool"] == "search_knowledge_base"
    assert len(result.content["results"]) == 1

    retrieval_service.retrieve.assert_called_once_with(
        query="database connection pool",
        limit=3,
    )


def test_registry_exposes_approved_tools() -> None:
    investigation_tools, _, _ = create_test_tools()
    registry = InvestigationToolRegistry(investigation_tools)

    available_tools = registry.get_available_tools()
    available_names = [
        tool["name"] for tool in available_tools
    ]

    assert available_names == [
        "inspect_incident_metrics",
        "search_knowledge_base",
    ]

    for tool in available_tools:
        assert tool["description"]
        assert tool["input_schema"]


def test_registry_rejects_unknown_tool() -> None:
    investigation_tools, _, _ = create_test_tools()
    registry = InvestigationToolRegistry(investigation_tools)

    with pytest.raises(
        ValueError,
        match="not approved for execution",
    ):
        registry.execute(
            name="delete_database",
            arguments={},
        )


def test_registry_rejects_invalid_tool_arguments() -> None:
    investigation_tools, metrics_service, _ = create_test_tools()
    registry = InvestigationToolRegistry(investigation_tools)

    with pytest.raises(ValidationError):
        registry.execute(
            name="inspect_incident_metrics",
            arguments={
                "start": "2026-12-03T18:15:00Z",
                "end": "2026-12-03T18:45:00Z",
                "unexpected_argument": "not allowed",
            },
        )

    metrics_service.investigate_range.assert_not_called()


def test_registry_executes_metrics_tool_and_preserves_evidence() -> None:
    investigation_tools, metrics_service, _ = create_test_tools()
    registry = InvestigationToolRegistry(investigation_tools)

    metric_result = create_metric_result()
    metrics_service.investigate_range.return_value = [
        metric_result
    ]

    result = registry.execute(
        name="inspect_incident_metrics",
        arguments={
            "start": "2026-12-03T18:15:00Z",
            "end": "2026-12-03T18:45:00Z",
        },
    )

    assert result.tool_name == "inspect_incident_metrics"
    assert result.metrics == [metric_result]
    assert result.metrics[0]["observations"][0]["samples"][1][
        "value"
    ] == 25.0


def test_registry_executes_knowledge_tool_and_preserves_evidence() -> None:
    investigation_tools, _, retrieval_service = create_test_tools()
    registry = InvestigationToolRegistry(investigation_tools)

    knowledge_chunk = create_knowledge_chunk()
    retrieval_service.retrieve.return_value = [knowledge_chunk]

    result = registry.execute(
        name="search_knowledge_base",
        arguments={
            "query": "database connection pool",
        },
    )

    assert result.tool_name == "search_knowledge_base"
    assert result.knowledge_chunks == [knowledge_chunk]
    assert result.knowledge_chunks[0].chunk_id == "chunk-001"
    assert result.knowledge_chunks[0].distance == 0.12
