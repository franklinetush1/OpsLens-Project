
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.incident import Incident
from app.models.user import User
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import InvestigationResult
from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.schemas.llm import LLMInvestigationResponse
from app.services import investigation_service
from app.services.investigation_service import (
    _get_incident_time,
    analyze_incident,
)
from app.services.llm_service import LLMService
from app.services.metrics_investigation_service import (
    MetricInvestigationResult,
    MetricRangeInvestigationResult,
)

# -------------------------------------------------------------------
# Rule-based investigation tests
# -------------------------------------------------------------------


def test_detects_hikari_connection_pool_exhaustion() -> None:
    incident = Incident(
        user_id=uuid4(),
        title="Database connection failure",
        description="Unable to acquire database connection",
        service_name="payment-service",
        severity="high",
        logs=[
            "HikariPool Active connections: 48/50",
            "Connection unavailable after 5000ms",
        ],
    )

    result = analyze_incident(incident)

    assert result.root_cause == "Database connection pool exhaustion"
    assert result.confidence == 0.85
    assert len(result.evidence) == 2
    assert len(result.recommendations) > 0


def test_returns_insufficient_evidence_for_unknown_failure() -> None:
    incident = Incident(
        user_id=uuid4(),
        title="Unknown service issue",
        description="The service is behaving unexpectedly.",
        service_name="notification-service",
        severity="medium",
        logs=["Unexpected response received"],
    )

    result = analyze_incident(incident)

    assert (
        result.root_cause
        == "Insufficient evidence to identify a root cause"
    )
    assert result.confidence == 0.2
    assert result.evidence == []
    assert len(result.recommendations) > 0


def test_detects_keywords_case_insensitively() -> None:
    incident = Incident(
        user_id=uuid4(),
        title="Connection failure",
        description="DATABASE CONNECTION POOL FAILURE",
        service_name="payment-service",
        severity="critical",
        logs=[],
    )

    result = analyze_incident(incident)

    assert result.root_cause == "Database connection pool exhaustion"


# -------------------------------------------------------------------
# Investigation lifecycle tests
# -------------------------------------------------------------------


def test_investigation_updates_incident(
    db_session: Session,
    test_session_factory: sessionmaker[Session],
    registered_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incident = Incident(
        user_id=registered_user.id,
        title="Connection failure",
        description="Unable to acquire database connection",
        service_name="payment-service",
        severity="high",
        logs=["HikariPool Active connections: 48/50"],
    )

    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    monkeypatch.setattr(
        investigation_service,
        "SessionLocal",
        test_session_factory,
    )

    def fail_ai_investigation(
        incident: Incident,
    ) -> InvestigationResult:
        raise RuntimeError("Simulated LLM failure")

    monkeypatch.setattr(
        investigation_service,
        "analyze_incident_with_ai",
        fail_ai_investigation,
    )

    investigation_service.investigate_incident(
        incident.id,
        registered_user.id,
    )

    updated_incident = IncidentRepository.get_by_id(
        db_session,
        incident.id,
        registered_user.id,
    )

    assert updated_incident is not None

    db_session.refresh(updated_incident)

    assert updated_incident.status == "completed"
    assert updated_incident.investigation_result is not None
    assert (
        updated_incident.investigation_result["root_cause"]
        == "Database connection pool exhaustion"
    )


def test_investigation_failure_sets_failed_status(
    db_session: Session,
    test_session_factory: sessionmaker[Session],
    registered_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incident = Incident(
        user_id=registered_user.id,
        title="Connection failure",
        description="Unable to acquire database connection",
        service_name="payment-service",
        severity="high",
        logs=["HikariPool Active connections: 48/50"],
    )

    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    def raise_error(
        incident_to_analyze: Incident,
    ) -> InvestigationResult:
        raise RuntimeError("Simulated investigation failure")

    monkeypatch.setattr(
        investigation_service,
        "SessionLocal",
        test_session_factory,
    )

    monkeypatch.setattr(
        investigation_service,
        "analyze_incident_with_ai",
        raise_error,
    )

    monkeypatch.setattr(
        investigation_service,
        "analyze_incident",
        raise_error,
    )

    investigation_service.investigate_incident(
        incident.id,
        registered_user.id,
    )

    updated_incident = IncidentRepository.get_by_id(
        db_session,
        incident.id,
        registered_user.id,
    )

    assert updated_incident is not None

    db_session.refresh(updated_incident)

    assert updated_incident.status == "failed"
    assert updated_incident.investigation_result is None


def test_investigation_does_not_access_another_users_incident(
    db_session: Session,
    test_session_factory: sessionmaker[Session],
    registered_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incident = Incident(
        user_id=registered_user.id,
        title="Connection failure",
        description="Unable to acquire database connection",
        service_name="payment-service",
        severity="high",
        logs=[],
    )

    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    monkeypatch.setattr(
        investigation_service,
        "SessionLocal",
        test_session_factory,
    )

    investigation_service.investigate_incident(
        incident.id,
        uuid4(),
    )

    db_session.refresh(incident)

    assert incident.status == "submitted"
    assert incident.investigation_result is None


# -------------------------------------------------------------------
# Incident timestamp tests
# -------------------------------------------------------------------


def test_uses_occurred_at_for_incident_time() -> None:
    expected_time = datetime(
        2026,
        12,
        3,
        18,
        30,
        tzinfo=timezone.utc,
    )

    incident = Incident(
        user_id=uuid4(),
        title="Connection failure",
        description="Unable to acquire database connection",
        service_name="payment-service",
        severity="high",
        logs=[],
        occurred_at=expected_time,
    )

    incident_time, source = _get_incident_time(incident)

    assert incident_time == expected_time
    assert source == "occurred_at"


def test_falls_back_to_created_at() -> None:
    created_time = datetime(
        2026,
        12,
        3,
        17,
        0,
        tzinfo=timezone.utc,
    )

    incident = Incident(
        user_id=uuid4(),
        title="Connection failure",
        description="Unable to acquire database connection",
        service_name="payment-service",
        severity="high",
        logs=[],
        created_at=created_time,
    )

    incident_time, source = _get_incident_time(incident)

    assert incident_time == created_time
    assert source == "created_at (estimated occurrence time)"


# -------------------------------------------------------------------
# Historical metrics integration tests
# -------------------------------------------------------------------



@pytest.mark.parametrize(
    ("occurred_at", "expected_source"),
    [
        (
            datetime(
                2026,
                12,
                3,
                18,
                30,
                tzinfo=timezone.utc,
            ),
            "occurred_at",
        ),
        (
            None,
            "created_at (estimated occurrence time)",
        ),
    ],
)
def test_ai_investigation_uses_incident_time_for_metrics(
    occurred_at: datetime | None,
    expected_source: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incident_time = datetime(
        2026,
        12,
        3,
        17,
        0,
        tzinfo=timezone.utc,
    )

    incident = Incident(
        user_id=uuid4(),
        title="Payment connection failure",
        description="Database connections are unavailable.",
        service_name="payment-service",
        severity="high",
        logs=["Connection pool exhausted"],
        occurred_at=occurred_at,
        created_at=incident_time,
    )

    captured_range: dict[str, object] = {}
    captured_llm_arguments: dict[str, object] = {}

    class FakeRetrievalService:
        def retrieve(
            self,
            query: str,
            limit: int,
        ) -> list[RetrievedKnowledgeChunk]:
            return []

    class FakeMetricsInvestigationService:
        def investigate_range(
            self,
            start: datetime,
            end: datetime,
            step: str = "30s",
        ) -> list[MetricRangeInvestigationResult]:
            captured_range["start"] = start
            captured_range["end"] = end
            captured_range["step"] = step
            return []

    fake_llm_service = LLMService(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="test-model",
    )

    def fake_generate_json(
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        return (
            '{"action": "tool_call", '
            '"tool_name": "inspect_incident_metrics", '
            '"arguments": {'
            f'"start": "{captured_range.get("expected_start", "")}", '
            f'"end": "{captured_range.get("expected_end", "")}", '
            '"step": "30s"}}'
        )

    def fake_investigate_with_llm(
        incident: Incident,
        retrieved_chunks: list[RetrievedKnowledgeChunk],
        llm_service: LLMService,
        metrics: (
            list[MetricRangeInvestigationResult]
            | list[MetricInvestigationResult]
            | None
        ) = None,
        incident_time_context: str | None = None,
    ) -> LLMInvestigationResponse:
        captured_llm_arguments["metrics"] = metrics
        captured_llm_arguments["incident_time_context"] = (
            incident_time_context
        )

        return LLMInvestigationResponse(
            root_cause="Database connection pool exhaustion",
            confidence=0.85,
            evidence=[],
            observations=[],
            analysis=[],
            hypotheses=[],
            recommendations=[],
            cited_chunk_ids=[],
            missing_information=[],
        )

    expected_time = occurred_at or incident_time
    expected_start = expected_time - timedelta(minutes=15)
    expected_end = expected_time + timedelta(minutes=15)

    captured_range["expected_start"] = expected_start.isoformat()
    captured_range["expected_end"] = expected_end.isoformat()

    monkeypatch.setattr(
        investigation_service,
        "get_retrieval_service",
        lambda: FakeRetrievalService(),
    )

    monkeypatch.setattr(
        investigation_service,
        "get_llm_service",
        lambda: fake_llm_service,
    )

    monkeypatch.setattr(
        investigation_service,
        "MetricsInvestigationService",
        FakeMetricsInvestigationService,
    )

    monkeypatch.setattr(
        fake_llm_service,
        "generate_json",
        fake_generate_json,
    )

    monkeypatch.setattr(
        investigation_service,
        "investigate_with_llm",
        fake_investigate_with_llm,
    )

    result = investigation_service.analyze_incident_with_ai(
        incident
    )

    assert captured_range["start"] == expected_start
    assert captured_range["end"] == expected_end
    assert captured_range["step"] == "30s"

    assert captured_llm_arguments["metrics"] == []

    context = captured_llm_arguments["incident_time_context"]

    assert isinstance(context, str)
    assert expected_time.isoformat() in context
    assert expected_source in context

    assert result.method == "llm_agent_rag"
    assert result.root_cause == (
        "Database connection pool exhaustion"
    )
