
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from app.services import investigation_service
from app.models.incident import Incident
from app.schemas.incident import InvestigationResult


INCIDENT_PAYLOAD = {
    "title": "Payment service connection failure",
    "description": (
        "The payment service cannot acquire database connections."
    ),
    "service_name": "payment-service",
    "severity": "high",
    "logs": [
        "HikariPool Active connections: 48/50",
        "ERROR Unable to acquire database connection",
    ],
}


def test_create_incident(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == INCIDENT_PAYLOAD["title"]
    assert data["service_name"] == "payment-service"
    assert data["severity"] == "high"
    assert "id" in data


def test_create_incident_without_authentication(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
    )

    assert response.status_code == 401


def test_create_incident_with_invalid_severity(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    payload = {
        **INCIDENT_PAYLOAD,
        "severity": "extreme",
    }

    response = client.post(
        "/api/v1/incidents",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 422


def test_list_incidents(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
        headers=auth_headers,
    )

    response = client.get(
        "/api/v1/incidents",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_incident_by_id(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    create_response = client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
        headers=auth_headers,
    )

    incident_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/incidents/{incident_id}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == incident_id


def test_get_nonexistent_incident(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get(
        f"/api/v1/incidents/{uuid4()}",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_user_cannot_access_another_users_incident(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    create_response = client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
        headers=auth_headers,
    )

    incident_id = create_response.json()["id"]

    registration_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "another@example.com",
            "password": "another-password-123",
        },
    )

    assert registration_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "another@example.com",
            "password": "another-password-123",
        },
    )

    second_token = login_response.json()["access_token"]

    second_headers = {
        "Authorization": f"Bearer {second_token}",
    }

    response = client.get(
        f"/api/v1/incidents/{incident_id}",
        headers=second_headers,
    )

    assert response.status_code == 404


def test_incident_list_is_user_specific(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
        headers=auth_headers,
    )

    client.post(
        "/api/v1/auth/register",
        json={
            "email": "listuser@example.com",
            "password": "another-password-123",
        },
    )

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "listuser@example.com",
            "password": "another-password-123",
        },
    )

    second_headers = {
        "Authorization": (
            f"Bearer {login_response.json()['access_token']}"
        ),
    }

    response = client.get(
        "/api/v1/incidents",
        headers=second_headers,
    )

    assert response.status_code == 200
    assert response.json() == []


def test_background_investigation_completes(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_ai_investigation(
        incident: Incident,
    ) -> InvestigationResult:
        raise RuntimeError("Simulated LLM failure")

    monkeypatch.setattr(
        investigation_service,
        "analyze_incident_with_ai",
        fail_ai_investigation,
    )

    create_response = client.post(
        "/api/v1/incidents",
        json=INCIDENT_PAYLOAD,
        headers=auth_headers,
    )

    assert create_response.status_code == 201

    incident_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/incidents/{incident_id}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"

    investigation_result = response.json()["investigation_result"]

    assert investigation_result is not None
    assert investigation_result["root_cause"] == (
        "Database connection pool exhaustion"
    )
    assert investigation_result["method"] == "rule_based_baseline"
