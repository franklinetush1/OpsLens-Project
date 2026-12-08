
import json
from datetime import datetime, timezone

import pytest

from app.models.incident import Incident
from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.schemas.llm import (
    InvestigationHypothesis,
    InvestigationObservation,
    LLMInvestigationResponse,
)
from app.services.llm_investigation_service import (
    build_evidence_catalogue,
    investigate_with_llm,
)
from app.services.llm_service import LLMService
from app.services.metrics_investigation_service import (
    MetricRangeInvestigationResult,
)


def create_incident() -> Incident:
    return Incident(
        title="Payment service database connection failure",
        description=(
            "Payment requests are failing because database "
            "connections are unavailable."
        ),
        service_name="payment-service",
        severity="high",
        logs=[
            "HikariPool Active connections: 48/50",
            "Connection unavailable after 5000ms",
        ],
    )


def create_knowledge_chunk() -> RetrievedKnowledgeChunk:
    return RetrievedKnowledgeChunk(
        chunk_id="RUNBOOK-001-chunk-0",
        source_id="RUNBOOK-001",
        title="Database Connection Pool",
        document_type="runbook",
        service="payment-service",
        category="database",
        content=(
            "Check whether database connections are being "
            "released correctly."
        ),
        file_path=(
            "knowledge_base/runbooks/database_connection_pool.md"
        ),
        chunk_index=0,
        distance=0.15,
    )


def create_llm_response(
    root_cause: str = "Database connection pool exhaustion",
    cited_chunk_ids: list[str] | None = None,
    with_reasoning: bool = False,
) -> LLMInvestigationResponse:
    observations: list[InvestigationObservation] = []
    analysis: list[str] = []
    hypotheses: list[InvestigationHypothesis] = []
    missing_information: list[str] = []

    if with_reasoning:
        observations = [
            InvestigationObservation(
                observation_id="OBS-001",
                observation=(
                    "Database connection usage is close to "
                    "the configured maximum."
                ),
                source_type="log",
                source_reference="LOG-001",
            )
        ]

        analysis = [
            (
                "High connection usage combined with connection "
                "acquisition failures suggests that requests may "
                "be waiting for available database connections."
            )
        ]

        hypotheses = [
            InvestigationHypothesis(
                description="Database connection pool exhaustion",
                confidence=0.85,
                supporting_observations=["OBS-001"],
                limitations=[
                    "Historical connection usage has not yet "
                    "been examined."
                ],
            )
        ]

        missing_information = [
            "Historical database connection utilization."
        ]

    return LLMInvestigationResponse(
        root_cause=root_cause,
        confidence=0.85 if with_reasoning else 0.9,
        evidence=[
            "HikariPool Active connections: 48/50"
        ],
        observations=observations,
        analysis=analysis,
        hypotheses=hypotheses,
        recommendations=[
            "Inspect database connection pool configuration."
        ],
        cited_chunk_ids=cited_chunk_ids or [],
        missing_information=missing_information,
    )


def test_generates_valid_investigation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llm_service = LLMService(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="test-model",
    )

    def fake_generate_structured(
        system_prompt: str,
        user_prompt: str,
        response_model: type[LLMInvestigationResponse],
    ) -> LLMInvestigationResponse:
        return create_llm_response(
            cited_chunk_ids=["RUNBOOK-001-chunk-0"]
        )

    monkeypatch.setattr(
        llm_service,
        "generate_structured",
        fake_generate_structured,
    )

    result = investigate_with_llm(
        incident=create_incident(),
        retrieved_chunks=[create_knowledge_chunk()],
        llm_service=llm_service,
    )

    assert result.root_cause == "Database connection pool exhaustion"
    assert result.cited_chunk_ids == ["RUNBOOK-001-chunk-0"]


def test_rejects_unknown_citation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llm_service = LLMService(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="test-model",
    )

    def fake_generate_structured(
        system_prompt: str,
        user_prompt: str,
        response_model: type[LLMInvestigationResponse],
    ) -> LLMInvestigationResponse:
        return create_llm_response(
            cited_chunk_ids=["UNKNOWN-CHUNK"]
        )

    monkeypatch.setattr(
        llm_service,
        "generate_structured",
        fake_generate_structured,
    )

    with pytest.raises(ValueError, match="not retrieved"):
        investigate_with_llm(
            incident=create_incident(),
            retrieved_chunks=[create_knowledge_chunk()],
            llm_service=llm_service,
        )


def test_accepts_reasoned_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llm_service = LLMService(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="test-model",
    )

    def fake_generate_structured(
        system_prompt: str,
        user_prompt: str,
        response_model: type[LLMInvestigationResponse],
    ) -> LLMInvestigationResponse:
        return create_llm_response(
            root_cause=(
                "Possible database connection pool exhaustion"
            ),
            with_reasoning=True,
        )

    monkeypatch.setattr(
        llm_service,
        "generate_structured",
        fake_generate_structured,
    )

    result = investigate_with_llm(
        incident=create_incident(),
        retrieved_chunks=[create_knowledge_chunk()],
        llm_service=llm_service,
    )

    assert result.root_cause == (
        "Possible database connection pool exhaustion"
    )
    assert len(result.observations) == 1
    assert len(result.analysis) == 1
    assert len(result.hypotheses) == 1
    assert result.hypotheses[0].supporting_observations == [
        "OBS-001"
    ]


def test_serializes_historical_metric_samples(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llm_service = LLMService(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="test-model",
    )

    captured_prompt = ""

    def fake_generate_structured(
        system_prompt: str,
        user_prompt: str,
        response_model: type[LLMInvestigationResponse],
    ) -> LLMInvestigationResponse:
        nonlocal captured_prompt
        captured_prompt = user_prompt
        return create_llm_response()

    monkeypatch.setattr(
        llm_service,
        "generate_structured",
        fake_generate_structured,
    )

    incident_time = datetime(
        2026, 12, 3, 18, 30, tzinfo=timezone.utc
    )

    historical_metrics: list[MetricRangeInvestigationResult] = [
        {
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
                            "value": 48.0,
                            "timestamp": incident_time,
                        },
                        {
                            "value": 0.0,
                            "timestamp": datetime(
                                2026,
                                12,
                                3,
                                18,
                                30,
                                30,
                                tzinfo=timezone.utc,
                            ),
                        },
                    ],
                }
            ],
            "error": None,
            "start": datetime(
                2026, 12, 3, 18, 15, tzinfo=timezone.utc
            ),
            "end": datetime(
                2026, 12, 3, 18, 45, tzinfo=timezone.utc
            ),
            "step": "30s",
        }
    ]

    investigate_with_llm(
        incident=create_incident(),
        retrieved_chunks=[create_knowledge_chunk()],
        llm_service=llm_service,
        metrics=historical_metrics,
        incident_time_context="Historical window around incident.",
    )

    prompt_data = json.loads(captured_prompt)
    metric = prompt_data["metrics"][0]

    assert len(metric["observations"]) == 2

    assert metric["observations"][0]["value"] == 48.0
    assert (
        metric["observations"][0]["source_reference"]
        == "METRIC-001"
    )

    assert metric["observations"][1]["value"] == 0.0
    assert (
        metric["observations"][1]["source_reference"]
        == "METRIC-002"
    )

    assert metric["observations"][0]["timestamp"] == (
        incident_time.isoformat()
    )

    assert metric["start"] == (
        "2026-12-03T18:15:00+00:00"
    )
    assert metric["end"] == (
        "2026-12-03T18:45:00+00:00"
    )
    assert metric["step"] == "30s"


def test_serializes_failed_metric_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llm_service = LLMService(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="test-model",
    )

    captured_prompt = ""

    def fake_generate_structured(
        system_prompt: str,
        user_prompt: str,
        response_model: type[LLMInvestigationResponse],
    ) -> LLMInvestigationResponse:
        nonlocal captured_prompt
        captured_prompt = user_prompt
        return create_llm_response(
            root_cause="Insufficient evidence"
        )

    monkeypatch.setattr(
        llm_service,
        "generate_structured",
        fake_generate_structured,
    )

    historical_metrics: list[MetricRangeInvestigationResult] = [
        {
            "name": "p95_latency",
            "description": (
                "95th percentile payment request duration."
            ),
            "observations": [],
            "error": "Prometheus connection failed.",
            "start": datetime(
                2026, 12, 3, 18, 15, tzinfo=timezone.utc
            ),
            "end": datetime(
                2026, 12, 3, 18, 45, tzinfo=timezone.utc
            ),
            "step": "30s",
        }
    ]

    investigate_with_llm(
        incident=create_incident(),
        retrieved_chunks=[],
        llm_service=llm_service,
        metrics=historical_metrics,
    )

    prompt_data = json.loads(captured_prompt)
    metric = prompt_data["metrics"][0]

    assert metric["observations"] == []
    assert metric["error"] == "Prometheus connection failed."

def test_builds_traceable_evidence_catalogue() -> None:
    incident = create_incident()
    chunk = create_knowledge_chunk()

    incident_time = datetime(
        2026, 12, 3, 18, 30, tzinfo=timezone.utc
    )

    metrics: list[MetricRangeInvestigationResult] = [
        {
            "name": "database_used_connections",
            "description": "Database connections currently in use.",
            "observations": [
                {
                    "query": 'sum(db_client_connections_usage{state="used"})',
                    "metric": {"service_name": "payment-service"},
                    "samples": [
                        {
                            "value": 48.0,
                            "timestamp": incident_time,
                        },
                        {
                            "value": 0.0,
                            "timestamp": incident_time,
                        },
                    ],
                }
            ],
            "error": None,
            "start": incident_time,
            "end": incident_time,
            "step": "2m",
        }
    ]

    catalogue = build_evidence_catalogue(
        incident=incident,
        retrieved_chunks=[chunk],
        metrics=metrics,
    )

    sources_by_reference = {
        source.source_reference: source
        for source in catalogue
    }

    # Original logs remain individually traceable.
    assert sources_by_reference["LOG-001"].content == (
        "HikariPool Active connections: 48/50"
    )
    assert sources_by_reference["LOG-002"].content == (
        "Connection unavailable after 5000ms"
    )

    # Each metric sample has its own reference.
    first_metric = sources_by_reference["METRIC-001"]
    assert first_metric.source_type == "metric"
    assert first_metric.value == 48.0
    assert first_metric.metric_name == "database_used_connections"
    assert first_metric.query == (
        'sum(db_client_connections_usage{state="used"})'
    )

    second_metric = sources_by_reference["METRIC-002"]
    assert second_metric.value == 0.0

    # Knowledge-document references retain retrieval metadata.
    knowledge_source = sources_by_reference[chunk.chunk_id]
    assert knowledge_source.source_type == "knowledge_document"
    assert knowledge_source.source_id == chunk.source_id
    assert knowledge_source.title == chunk.title
    assert knowledge_source.file_path == chunk.file_path
    assert knowledge_source.distance == chunk.distance


def test_failed_metric_query_creates_no_metric_evidence() -> None:
    incident = create_incident()

    metrics: list[MetricRangeInvestigationResult] = [
        {
            "name": "p95_latency",
            "description": "95th percentile payment request duration.",
            "observations": [],
            "error": "Prometheus connection failed.",
            "start": datetime(
                2026, 12, 3, 18, 15, tzinfo=timezone.utc
            ),
            "end": datetime(
                2026, 12, 3, 18, 45, tzinfo=timezone.utc
            ),
            "step": "2m",
        }
    ]

    catalogue = build_evidence_catalogue(
        incident=incident,
        retrieved_chunks=[],
        metrics=metrics,
    )

    assert all(
        source.source_type != "metric"
        for source in catalogue
    )