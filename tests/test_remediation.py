
from datetime import datetime, timedelta, timezone
from typing import cast
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.services.remediation_verification_service import (
    RemediationVerificationService,
    VerificationResult,
)


DECISION_PAYLOAD = {
    "recommendation": "Restart the payment service after checking its dependencies.",
    "decision": "accepted",
}

MODIFIED_DECISION_PAYLOAD = {
    "recommendation": "Restart the payment service after checking its dependencies.",
    "decision": "modified",
    "modified_recommendation": (
        "Inspect downstream dependencies, then restart the payment service."
    ),
}

IMPLEMENTATION_PAYLOAD = {
    "implementation_notes": (
        "Checked dependencies and restarted the payment service."
    ),
}

VERIFICATION_PAYLOAD = {
    "thresholds": {
        "max_p95_latency_seconds": 2.0,
        "max_http_5xx_rate": 0.01,
    },
}


def create_incident(
    client: TestClient,
    auth_headers: dict[str, str],
) -> str:
    response = client.post(
        "/api/v1/incidents",
        json={
            "title": "Payment service errors",
            "description": "Payment requests are returning HTTP 5xx errors.",
            "service_name": "payment-service",
            "severity": "high",
            "logs": ["HTTP 500 returned by payment endpoint"],
        },
        headers=auth_headers,
    )

    assert response.status_code == 201
    return str(response.json()["id"])


def record_accepted_decision(
    client: TestClient,
    auth_headers: dict[str, str],
    incident_id: str,
) -> dict[str, object]:
    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=DECISION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 201
    return cast(dict[str, object], response.json())


def test_record_accepted_decision(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=DECISION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["decision"] == "accepted"
    assert data["status"] == "accepted"
    assert data["recommendation"] == DECISION_PAYLOAD["recommendation"]
    assert data["decided_by"] is not None
    assert len(data["events"]) == 1
    assert data["events"][0]["event_type"] == "decision_recorded"


def test_record_rejected_decision(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    payload = {
        **DECISION_PAYLOAD,
        "decision": "rejected",
    }

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 201
    assert response.json()["decision"] == "rejected"
    assert response.json()["status"] == "rejected"


def test_record_modified_decision(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=MODIFIED_DECISION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["decision"] == "modified"
    assert data["modified_recommendation"] == (
        MODIFIED_DECISION_PAYLOAD["modified_recommendation"]
    )
    assert data["status"] == "accepted"


def test_modified_decision_requires_modified_recommendation(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    payload = {
        "recommendation": DECISION_PAYLOAD["recommendation"],
        "decision": "modified",
    }

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 422


def test_duplicate_decision_returns_conflict(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    record_accepted_decision(client, auth_headers, incident_id)

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=DECISION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 409


def test_implementation_requires_decision(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/implementation",
        json=IMPLEMENTATION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_rejected_recommendation_cannot_be_implemented(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    payload = {
        **DECISION_PAYLOAD,
        "decision": "rejected",
    }

    client.post(
        f"/api/v1/incidents/{incident_id}/remediation/decision",
        json=payload,
        headers=auth_headers,
    )

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/implementation",
        json=IMPLEMENTATION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 409


def test_record_implementation(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    record_accepted_decision(client, auth_headers, incident_id)

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/implementation",
        json=IMPLEMENTATION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "implemented"
    assert data["implementation_notes"] == (
        IMPLEMENTATION_PAYLOAD["implementation_notes"]
    )
    assert data["implemented_by"] is not None
    assert data["implemented_at"] is not None
    assert data["events"][-1]["event_type"] == "implementation_recorded"


def test_implementation_cannot_be_recorded_twice(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    record_accepted_decision(client, auth_headers, incident_id)

    client.post(
        f"/api/v1/incidents/{incident_id}/remediation/implementation",
        json=IMPLEMENTATION_PAYLOAD,
        headers=auth_headers,
    )

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/implementation",
        json=IMPLEMENTATION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 409


def test_verification_requires_implementation(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    record_accepted_decision(client, auth_headers, incident_id)

    response = client.post(
        f"/api/v1/incidents/{incident_id}/remediation/verify",
        json=VERIFICATION_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 409


def test_get_remediation(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    record_accepted_decision(client, auth_headers, incident_id)

    response = client.get(
        f"/api/v1/incidents/{incident_id}/remediation",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "accepted"


def test_get_remediation_when_none_exists(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    response = client.get(
        f"/api/v1/incidents/{incident_id}/remediation",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_remediation_requires_authentication(
    client: TestClient,
) -> None:
    incident_id = uuid4()

    response = client.get(
        f"/api/v1/incidents/{incident_id}/remediation",
    )

    assert response.status_code == 401


def test_user_cannot_access_another_users_remediation(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    incident_id = create_incident(client, auth_headers)

    record_accepted_decision(client, auth_headers, incident_id)

    registration_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "remediation-user@example.com",
            "password": "another-password-123",
        },
    )

    assert registration_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "remediation-user@example.com",
            "password": "another-password-123",
        },
    )

    second_headers = {
        "Authorization": (
            f"Bearer {login_response.json()['access_token']}"
        ),
    }

    response = client.get(
        f"/api/v1/incidents/{incident_id}/remediation",
        headers=second_headers,
    )

    assert response.status_code == 404


def test_verification_service_rejects_early_verification() -> None:
    service = RemediationVerificationService()

    implemented_at = datetime.now(timezone.utc)

    with pytest.raises(ValueError, match="At least 10 minutes"):
        service.verify(
            implemented_at=implemented_at,
            thresholds={
                "max_p95_latency_seconds": 2.0,
            },
            now=implemented_at + timedelta(minutes=5),
        )


def test_verification_service_rejects_naive_timestamp() -> None:
    service = RemediationVerificationService()

    with pytest.raises(ValueError, match="timezone-aware"):
        service.verify(
            implemented_at=datetime.now(),
            thresholds={
                "max_p95_latency_seconds": 2.0,
            },
        )


@pytest.mark.parametrize(
    ("maximum_observed", "expected_outcome"),
    [
        (1.5, "recovered"),
        (3.0, "unresolved"),
    ],
)
def test_verification_service_evaluates_thresholds(
    monkeypatch: pytest.MonkeyPatch,
    maximum_observed: float,
    expected_outcome: str,
) -> None:
    service = RemediationVerificationService()

    def fake_investigate_range(
        start: datetime,
        end: datetime,
        step: str,
    ) -> list[dict[str, object]]:
        return [
            {
                "name": "p95_latency",
                "description": "Payment API p95 latency",
                "error": None,
                "observations": [
                    {
                        "timestamp": start,
                        "samples": [{"value": maximum_observed}],
                    },
                    {
                        "timestamp": end,
                        "samples": [{"value": maximum_observed}],
                    },
                ],
            }
        ]

    monkeypatch.setattr(
        service.metrics_service,
        "investigate_range",
        fake_investigate_range,
    )

    implemented_at = datetime.now(timezone.utc)
    verification_result = service.verify(
        implemented_at=implemented_at,
        thresholds={
            "max_p95_latency_seconds": 2.0,
        },
        now=implemented_at + timedelta(minutes=11),
    )

    assert verification_result["outcome"] == expected_outcome


def test_verification_service_returns_inconclusive_for_missing_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = RemediationVerificationService()

    def fake_investigate_range(
        start: datetime,
        end: datetime,
        step: str,
    ) -> list[dict[str, object]]:
        return [
            {
                "name": "p95_latency",
                "description": "Payment API p95 latency",
                "error": None,
                "observations": [],
            }
        ]

    monkeypatch.setattr(
        service.metrics_service,
        "investigate_range",
        fake_investigate_range,
    )

    implemented_at = datetime.now(timezone.utc)

    result = service.verify(
        implemented_at=implemented_at,
        thresholds={
            "max_p95_latency_seconds": 2.0,
        },
        now=implemented_at + timedelta(minutes=11),
    )

    assert result["outcome"] == "inconclusive"
