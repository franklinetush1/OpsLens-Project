
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.models.user import User
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import IncidentCreate


def test_create_incident(
    db_session: Session,
    registered_user: User,
) -> None:
    incident_data = IncidentCreate(
        title="Payment service failure",
        description="Payment requests are failing.",
        service_name="payment-service",
        severity="high",
        logs=["Database connection unavailable"],
    )

    incident = IncidentRepository.create(
        db_session,
        incident_data,
        registered_user.id,
    )

    assert incident.id is not None
    assert incident.user_id == registered_user.id
    assert incident.title == incident_data.title
    assert incident.status == "submitted"


def test_get_all_returns_only_users_incidents(
    db_session: Session,
    registered_user: User,
) -> None:
    first_incident = Incident(
        user_id=registered_user.id,
        title="First incident",
        description="First incident description",
        service_name="payment-service",
        severity="high",
        logs=[],
    )

    second_incident = Incident(
        user_id=uuid4(),
        title="Second incident",
        description="Second incident description",
        service_name="notification-service",
        severity="medium",
        logs=[],
    )

    db_session.add(first_incident)
    db_session.commit()

    # The second incident needs a real owner because of the foreign key.
    second_user = User(
        email="second-owner@example.com",
        hashed_password="test-hash",
    )
    db_session.add(second_user)
    db_session.commit()

    second_incident.user_id = second_user.id
    db_session.add(second_incident)
    db_session.commit()

    incidents = IncidentRepository.get_all(
        db_session,
        registered_user.id,
    )

    assert len(incidents) == 1
    assert incidents[0].title == "First incident"


def test_get_by_id_returns_none_for_wrong_owner(
    db_session: Session,
    registered_user: User,
) -> None:
    incident = Incident(
        user_id=registered_user.id,
        title="Payment failure",
        description="Payment processing failed.",
        service_name="payment-service",
        severity="high",
        logs=[],
    )

    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    result = IncidentRepository.get_by_id(
        db_session,
        incident.id,
        uuid4(),
    )

    assert result is None


def test_update_investigation(
    db_session: Session,
    registered_user: User,
) -> None:
    incident = Incident(
        user_id=registered_user.id,
        title="Payment failure",
        description="Payment processing failed.",
        service_name="payment-service",
        severity="high",
        logs=[],
    )

    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    result = IncidentRepository.update_investigation(
        db_session,
        incident.id,
        registered_user.id,
        "completed",
        {
            "root_cause": "Database connection pool exhaustion",
            "confidence": 0.85,
            "evidence": ["HikariPool Active connections: 48/50"],
            "recommendations": [
                "Inspect connection pool configuration."
            ],
            "method": "rule_based_baseline",
        },
    )

    assert result is not None
    assert result.status == "completed"
    assert result.investigation_result is not None


def test_update_investigation_returns_none_for_wrong_owner(
    db_session: Session,
    registered_user: User,
) -> None:
    incident = Incident(
        user_id=registered_user.id,
        title="Payment failure",
        description="Payment processing failed.",
        service_name="payment-service",
        severity="high",
        logs=[],
    )

    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    result = IncidentRepository.update_investigation(
        db_session,
        incident.id,
        uuid4(),
        "completed",
        None,
    )

    assert result is None
    assert incident.status == "submitted"
