
import os
import secrets
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    status,
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.repositories.incident_repository import IncidentRepository
from app.repositories.user_repository import UserRepository
from app.schemas.incident import IncidentCreate
from app.schemas.grafana_webhook import (
    GrafanaAlert,
    GrafanaAlertResult,
    GrafanaWebhookPayload,
    GrafanaWebhookResponse,
)
from app.services.investigation_service import investigate_incident


router = APIRouter(
    prefix="/api/v1/webhooks",
    tags=["webhooks"],
)

grafana_bearer_scheme = HTTPBearer(
    scheme_name="GrafanaBearer",
    auto_error=False,
)


def get_grafana_owner_id() -> UUID:
    configured_user_id = os.getenv("GRAFANA_USER_ID")

    if not configured_user_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Grafana integration owner is not configured.",
        )

    try:
        return UUID(configured_user_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Grafana integration owner ID is invalid.",
        ) from None


def validate_grafana_secret(
    credentials: HTTPAuthorizationCredentials | None,
) -> None:
    expected_secret = os.getenv("GRAFANA_WEBHOOK_SECRET")

    if not expected_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Grafana webhook authentication is not configured.",
        )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    provided_secret = credentials.credentials

    if not secrets.compare_digest(provided_secret, expected_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def build_incident_data(alert: GrafanaAlert) -> IncidentCreate:
    labels = alert.labels
    annotations = alert.annotations

    alert_name = labels.get("alertname", "Grafana alert")

    service_name = (
        labels.get("service")
        or labels.get("service_name")
        or labels.get("job")
        or "unknown-service"
    )

    severity_label = labels.get("severity", "medium").lower()

    if severity_label not in {"low", "medium", "high", "critical"}:
        severity_label = "medium"

    summary = annotations.get("summary", alert_name)

    description = annotations.get(
        "description",
        annotations.get("summary", alert_name),
    )

    title = summary if len(summary) >= 5 else f"Alert: {summary}"

    incident_description = (
        description
        if len(description) >= 10
        else f"Grafana alert {alert_name}: {description}"
    )

    return IncidentCreate(
        title=title[:150],
        description=incident_description,
        service_name=service_name[:100],
        severity=severity_label,
        logs=[],
        occurred_at=alert.startsAt,
    )


@router.post(
    "/grafana",
    response_model=GrafanaWebhookResponse,
)
def receive_grafana_webhook(
    payload: GrafanaWebhookPayload,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(
        grafana_bearer_scheme
    ),
) -> GrafanaWebhookResponse:
    validate_grafana_secret(credentials)

    owner_id = get_grafana_owner_id()

    owner = UserRepository.get_by_id(db, owner_id)

    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configured Grafana integration owner does not exist.",
        )

    results: list[GrafanaAlertResult] = []

    for alert in payload.alerts:
        existing_incident = (
            IncidentRepository.get_by_grafana_fingerprint(
                db,
                alert.fingerprint,
            )
        )

        if alert.status == "resolved":
            if existing_incident is None:
                results.append(
                    GrafanaAlertResult(
                        fingerprint=alert.fingerprint,
                        status="ignored",
                    )
                )
                continue

            IncidentRepository.update_alert_lifecycle(
                db=db,
                incident_id=existing_incident.id,
                alert_status="resolved",
                resolved_at=alert.endsAt,
            )

            results.append(
                GrafanaAlertResult(
                    fingerprint=alert.fingerprint,
                    status="resolved",
                    incident_id=str(existing_incident.id),
                )
            )
            continue

        if existing_incident is not None:
            results.append(
                GrafanaAlertResult(
                    fingerprint=alert.fingerprint,
                    status="duplicate",
                    incident_id=str(existing_incident.id),
                )
            )
            continue

        incident_data = build_incident_data(alert)

        try:
            incident = IncidentRepository.create(
                db=db,
                incident_data=incident_data,
                user_id=owner_id,
                grafana_fingerprint=alert.fingerprint,
                alert_status="firing",
            )

        except IntegrityError:
            db.rollback()

            existing_incident = (
                IncidentRepository.get_by_grafana_fingerprint(
                    db,
                    alert.fingerprint,
                )
            )

            if existing_incident is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Unable to create Grafana incident.",
                ) from None

            results.append(
                GrafanaAlertResult(
                    fingerprint=alert.fingerprint,
                    status="duplicate",
                    incident_id=str(existing_incident.id),
                )
            )
            continue

        background_tasks.add_task(
            investigate_incident,
            incident.id,
            owner_id,
        )

        results.append(
            GrafanaAlertResult(
                fingerprint=alert.fingerprint,
                status="created",
                incident_id=str(incident.id),
            )
        )

    return GrafanaWebhookResponse(results=results)
