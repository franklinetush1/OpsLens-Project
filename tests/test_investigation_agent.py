
from datetime import datetime, timezone
from typing import cast
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.agents.investigation_agent import (
    InvestigationAgent,
    InvestigationAgentResult,
)
from app.agents.schemas import (
    AgentDecision,
    AgentStructuredDecision,
)
from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.llm_service import LLMService
from app.services.metrics_investigation_service import (
    MetricRangeInvestigationResult,
)
from app.tools.tool_registry import InvestigationToolRegistry
from app.tools.tool_result import ToolExecutionResult


def create_metric_result() -> MetricRangeInvestigationResult:
    timestamp = datetime(
        2026, 12, 3, 18, 15, tzinfo=timezone.utc
    )

    return {
        "name": "database_used_connections",
        "description": (
            "Number of database connections currently in use."
        ),
        "observations": [
            {
                "query": (
                    'sum(db_client_connections_usage{state="used"})'
                ),
                "metric": {
                    "service_name": "payment-service"
                },
                "samples": [
                    {
                        "value": 25.0,
                        "timestamp": timestamp,
                    }
                ],
            }
        ],
        "error": None,
        "start": timestamp,
        "end": datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
        "step": "30s",
    }


def create_knowledge_chunk() -> RetrievedKnowledgeChunk:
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


def finish_decision() -> AgentStructuredDecision:
    return AgentStructuredDecision(
        action="finish",
        tool_name=None,
        start=None,
        end=None,
        step=None,
        query=None,
        limit=None,
    )


def tool_decision(
    tool_name: str,
    start: str | None = None,
    end: str | None = None,
    step: str | None = None,
    query: str | None = None,
    limit: int | None = None,
) -> AgentStructuredDecision:
    return AgentStructuredDecision(
        action="tool_call",
        tool_name=tool_name,
        start=start,
        end=end,
        step=step,
        query=query,
        limit=limit,
    )


def create_agent(
    decisions: list[AgentStructuredDecision],
    tool_results: list[ToolExecutionResult] | None = None,
    max_tool_calls: int = 3,
) -> tuple[InvestigationAgent, Mock, Mock]:
    """Create an investigation agent with configured mocks."""

    llm_service = Mock(spec=LLMService)
    llm_service.generate_structured.side_effect = decisions

    tool_registry = Mock(spec=InvestigationToolRegistry)

    tool_registry.get_available_tools.return_value = [
        {
            "name": "inspect_incident_metrics",
            "description": (
                "Retrieve approved historical Prometheus metrics."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "start": {"type": "string"},
                    "end": {"type": "string"},
                    "step": {"type": "string"},
                },
                "required": ["start", "end"],
            },
        },
        {
            "name": "search_knowledge_base",
            "description": (
                "Search operational runbooks and historical incidents."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    ]

    if tool_results is not None:
        tool_registry.execute.side_effect = tool_results

    agent = InvestigationAgent(
        llm_service=cast(LLMService, llm_service),
        tool_registry=cast(
            InvestigationToolRegistry,
            tool_registry,
        ),
        max_tool_calls=max_tool_calls,
    )

    return agent, llm_service, tool_registry


def test_agent_decision_rejects_unknown_action() -> None:
    with pytest.raises(ValidationError):
        AgentDecision.model_validate(
            {
                "action": "delete",
            }
        )


def test_agent_decision_requires_tool_name() -> None:
    with pytest.raises(ValidationError):
        AgentDecision.model_validate(
            {
                "action": "tool_call",
            }
        )


def test_agent_rejects_empty_incident_context() -> None:
    agent, _, _ = create_agent([])

    with pytest.raises(
        ValueError,
        match="Incident context cannot be empty",
    ):
        agent.investigate(
            incident_context=" ",
            start=datetime(
                2026, 12, 3, 18, 15, tzinfo=timezone.utc
            ),
            end=datetime(
                2026, 12, 3, 18, 45, tzinfo=timezone.utc
            ),
        )


def test_agent_rejects_invalid_time_range() -> None:
    agent, _, _ = create_agent([])

    with pytest.raises(
        ValueError,
        match="End time must be later",
    ):
        agent.investigate(
            incident_context="Payment service connection failures",
            start=datetime(
                2026, 12, 3, 18, 45, tzinfo=timezone.utc
            ),
            end=datetime(
                2026, 12, 3, 18, 15, tzinfo=timezone.utc
            ),
        )


def test_agent_stops_when_llm_requests_finish() -> None:
    agent, llm_service, tool_registry = create_agent(
        decisions=[finish_decision()]
    )

    result = agent.investigate(
        incident_context="Payment service connection failures",
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
    )

    assert result.completed is True
    assert result.metrics == []
    assert result.knowledge_chunks == []
    assert llm_service.generate_structured.call_count == 1
    tool_registry.execute.assert_not_called()


def test_agent_executes_approved_tool_and_collects_metrics() -> None:
    metric_result = create_metric_result()

    tool_result = ToolExecutionResult(
        tool_name="inspect_incident_metrics",
        content={
            "tool": "inspect_incident_metrics",
            "results": [],
        },
        metrics=[metric_result],
    )

    agent, _, tool_registry = create_agent(
        decisions=[
            tool_decision(
                tool_name="inspect_incident_metrics",
                start="2026-12-03T18:15:00Z",
                end="2026-12-03T18:45:00Z",
            ),
            finish_decision(),
        ],
        tool_results=[tool_result],
    )

    result = agent.investigate(
        incident_context="Payment service connection failures",
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
    )

    assert result.completed is True
    assert result.metrics == [metric_result]
    assert result.knowledge_chunks == []
    assert result.tool_history[0]["action"] == "executed"

    tool_registry.execute.assert_called_once()


def test_agent_collects_knowledge_chunks() -> None:
    knowledge_chunk = create_knowledge_chunk()

    tool_result = ToolExecutionResult(
        tool_name="search_knowledge_base",
        content={
            "tool": "search_knowledge_base",
            "results": [],
        },
        knowledge_chunks=[knowledge_chunk],
    )

    agent, _, _ = create_agent(
        decisions=[
            tool_decision(
                tool_name="search_knowledge_base",
                query="database connection pool",
            ),
            finish_decision(),
        ],
        tool_results=[tool_result],
    )

    result = agent.investigate(
        incident_context="Payment service connection failures",
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
    )

    assert result.knowledge_chunks == [knowledge_chunk]
    assert result.knowledge_chunks[0].chunk_id == "chunk-001"


def test_agent_prevents_duplicate_tool_calls() -> None:
    agent, _, tool_registry = create_agent(
        decisions=[
            tool_decision(
                tool_name="search_knowledge_base",
                query="database connection pool",
            ),
            tool_decision(
                tool_name="search_knowledge_base",
                query="database connection pool",
            ),
            finish_decision(),
        ],
        tool_results=[
            ToolExecutionResult(
                tool_name="search_knowledge_base",
                content={"results": []},
                knowledge_chunks=[create_knowledge_chunk()],
            )
        ],
    )

    result = agent.investigate(
        incident_context="Payment service connection failures",
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
    )

    assert tool_registry.execute.call_count == 1
    assert any(
        entry["action"] == "rejected"
        for entry in result.tool_history
    )


def test_agent_respects_maximum_tool_calls() -> None:
    agent, llm_service, tool_registry = create_agent(
        decisions=[
            tool_decision(
                tool_name="search_knowledge_base",
                query="database pool",
            ),
            tool_decision(
                tool_name="search_knowledge_base",
                query="database timeout",
            ),
            tool_decision(
                tool_name="search_knowledge_base",
                query="database connections",
            ),
        ],
        tool_results=[
            ToolExecutionResult(
                tool_name="search_knowledge_base",
                content={"results": []},
            ),
            ToolExecutionResult(
                tool_name="search_knowledge_base",
                content={"results": []},
            ),
            ToolExecutionResult(
                tool_name="search_knowledge_base",
                content={"results": []},
            ),
        ],
        max_tool_calls=3,
    )

    result: InvestigationAgentResult = agent.investigate(
        incident_context="Payment service connection failures",
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
    )

    assert llm_service.generate_structured.call_count == 3
    assert tool_registry.execute.call_count == 3
    assert len(result.tool_history) == 3
    assert result.completed is False


def test_agent_deduplicates_knowledge_chunks() -> None:
    knowledge_chunk = create_knowledge_chunk()

    tool_result = ToolExecutionResult(
        tool_name="search_knowledge_base",
        content={"results": []},
        knowledge_chunks=[
            knowledge_chunk,
            knowledge_chunk,
        ],
    )

    agent, _, _ = create_agent(
        decisions=[
            tool_decision(
                tool_name="search_knowledge_base",
                query="database pool",
            ),
            finish_decision(),
        ],
        tool_results=[tool_result],
    )

    result = agent.investigate(
        incident_context="Payment service connection failures",
        start=datetime(
            2026, 12, 3, 18, 15, tzinfo=timezone.utc
        ),
        end=datetime(
            2026, 12, 3, 18, 45, tzinfo=timezone.utc
        ),
    )

    assert len(result.knowledge_chunks) == 1
