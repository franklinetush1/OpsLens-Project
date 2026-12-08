
from datetime import datetime, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import grafana_webhook
from app.models.incident import Incident
from app.models.user import User


GRAFANA_WEBHOOK_URL = "/api/v1/webhooks/grafana"
GRAFANA_SECRET = "test-grafana-webhook-secret"

FIRING_ALERT = {
    "receiver": "opslens",
    "status": "firing",
    "alerts": [
        {
            "status": "firing",
            "labels": {
                "alertname": "HighDatabaseConnections",
                "service": "payment-service",
                "severity": "critical",
            },
            "annotations": {
                "summary": "Payment database connections are high",
                "description": (
                    "The payment service is approaching its "
                    "database connection limit."
                ),
            },
            "startsAt": "2026-12-03T15:30:00Z",
            "endsAt": "0001-01-01T00:00:00Z",
            "fingerprint": "grafana-test-fingerprint-001",
        }
    ],
}

RESOLVED_ALERT = {
    "receiver": "opslens",
    "status": "resolved",
    "alerts": [
        {
            "status": "resolved",
            "labels": {
                "alertname": "HighDatabaseConnections",
                "service": "payment-service",
                "severity": "critical",
            },
            "annotations": {
                "summary": "Payment database connections are high",
                "description": (
                    "The payment service is approaching its "
                    "database connection limit."
                ),
            },
            "startsAt": "2026-12-03T15:30:00Z",
            "endsAt": "2026-12-03T16:00:00Z",
            "fingerprint": "grafana-test-fingerprint-001",
        }
    ],
}


@pytest.fixture
def grafana_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {GRAFANA_SECRET}"}


@pytest.fixture
def configure_grafana(
    registered_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> UUID:
    monkeypatch.setenv("GRAFANA_WEBHOOK_SECRET", GRAFANA_SECRET)
    monkeypatch.setenv("GRAFANA_USER_ID", str(registered_user.id))

    monkeypatch.setattr(
        grafana_webhook,
        "investigate_incident",
        lambda incident_id, user_id: None,
    )

    return registered_user.id


def test_firing_alert_creates_incident(
    client: TestClient,
    db_session: Session,
    configure_grafana: UUID,
    grafana_headers: dict[str, str],
) -> None:
    response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers=grafana_headers,
    )

    assert response.status_code == 200

    result = response.json()["results"][0]

    assert result["fingerprint"] == "grafana-test-fingerprint-001"
    assert result["status"] == "created"
    assert result["incident_id"] is not None

    incident = db_session.get(Incident, UUID(result["incident_id"]))

    assert incident is not None
    assert incident.grafana_fingerprint == "grafana-test-fingerprint-001"
    assert incident.alert_status == "firing"
    assert incident.resolved_at is None
    assert incident.service_name == "payment-service"
    assert incident.severity == "critical"
    assert incident.user_id == configure_grafana


def test_duplicate_firing_alert_does_not_create_another_incident(
    client: TestClient,
    db_session: Session,
    configure_grafana: UUID,
    grafana_headers: dict[str, str],
) -> None:
    first_response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers=grafana_headers,
    )

    second_response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers=grafana_headers,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_result = first_response.json()["results"][0]
    second_result = second_response.json()["results"][0]

    assert first_result["status"] == "created"
    assert second_result["status"] == "duplicate"
    assert second_result["incident_id"] == first_result["incident_id"]

    incidents = (
        db_session.query(Incident)
        .filter(
            Incident.grafana_fingerprint
            == "grafana-test-fingerprint-001"
        )
        .all()
    )

    assert len(incidents) == 1


def test_resolved_alert_updates_existing_incident(
    client: TestClient,
    db_session: Session,
    configure_grafana: UUID,
    grafana_headers: dict[str, str],
) -> None:
    create_response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers=grafana_headers,
    )

    assert create_response.status_code == 200

    incident_id = UUID(
        create_response.json()["results"][0]["incident_id"]
    )

    resolution_response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=RESOLVED_ALERT,
        headers=grafana_headers,
    )

    assert resolution_response.status_code == 200

    result = resolution_response.json()["results"][0]

    assert result["status"] == "resolved"
    assert result["incident_id"] == str(incident_id)

    db_session.expire_all()
    incident = db_session.get(Incident, incident_id)

    assert incident is not None
    assert incident.alert_status == "resolved"
    assert incident.resolved_at == datetime(
        2026, 12, 3, 16, 0, tzinfo=timezone.utc
    )


def test_resolved_alert_without_existing_incident_is_ignored(
    client: TestClient,
    configure_grafana: UUID,
    grafana_headers: dict[str, str],
) -> None:
    response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=RESOLVED_ALERT,
        headers=grafana_headers,
    )

    assert response.status_code == 200

    result = response.json()["results"][0]

    assert result["status"] == "ignored"
    assert result["incident_id"] is None


def test_grafana_webhook_without_credentials_returns_401(
    client: TestClient,
    configure_grafana: UUID,
) -> None:
    response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
    )

    assert response.status_code == 401


def test_grafana_webhook_with_invalid_credentials_returns_401(
    client: TestClient,
    configure_grafana: UUID,
) -> None:
    response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers={"Authorization": "Bearer invalid-secret"},
    )

    assert response.status_code == 401


def test_grafana_webhook_without_configured_secret_returns_503(
    client: TestClient,
    registered_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GRAFANA_WEBHOOK_SECRET", raising=False)
    monkeypatch.setenv("GRAFANA_USER_ID", str(registered_user.id))

    response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers={"Authorization": f"Bearer {GRAFANA_SECRET}"},
    )

    assert response.status_code == 503


def test_grafana_webhook_with_invalid_owner_id_returns_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GRAFANA_WEBHOOK_SECRET", GRAFANA_SECRET)
    monkeypatch.setenv("GRAFANA_USER_ID", "not-a-valid-uuid")

    response = client.post(
        GRAFANA_WEBHOOK_URL,
        json=FIRING_ALERT,
        headers={"Authorization": f"Bearer {GRAFANA_SECRET}"},
    )

    assert response.status_code == 503
