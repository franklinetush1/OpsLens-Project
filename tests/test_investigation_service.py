
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.incident import Incident
from app.models.user import User
from app.repositories.incident_repository import IncidentRepository
from app.services import investigation_service
from app.services.investigation_service import analyze_incident
from app.schemas.incident import InvestigationResult
from datetime import datetime,timezone
from app.services.investigation_service import _get_incident_time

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

    def fail_ai_investigation(incident: Incident) -> InvestigationResult:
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

    def raise_error(incident_to_analyze: Incident) -> InvestigationResult:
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
        2026, 12, 3, 17, 0,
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