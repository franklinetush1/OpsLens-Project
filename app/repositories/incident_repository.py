from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from datetime import datetime
from app.models.incident import Incident
from app.schemas.incident import IncidentCreate


class IncidentRepository:

    @staticmethod
    def create(
        db: Session,
        incident_data: IncidentCreate,
        user_id: UUID,
        grafana_fingerprint: str | None = None,
        alert_status: str | None = None,
    ) -> Incident:

        new_incident = Incident(
            user_id=user_id,
            title=incident_data.title,
            description=incident_data.description,
            service_name=incident_data.service_name,
            severity=incident_data.severity,
            logs=incident_data.logs,
            occurred_at=incident_data.occurred_at,
            grafana_fingerprint=grafana_fingerprint,
            alert_status=alert_status,
        )

        db.add(new_incident)
        db.commit()
        db.refresh(new_incident)

        return new_incident

    @staticmethod
    def get_all(
        db: Session,
        user_id: UUID,
    ) -> list[Incident]:

        statement = (
            select(Incident)
            .where(Incident.user_id == user_id)
            .order_by(Incident.created_at.desc())
        )

        return list(db.scalars(statement).all())

    @staticmethod
    def get_by_id(
        db: Session,
        incident_id: UUID,
        user_id: UUID,
    ) -> Incident | None:

        statement = select(Incident).where(
            Incident.id == incident_id,
            Incident.user_id == user_id,
        )

        return db.scalar(statement)

    @staticmethod
    def get_by_grafana_fingerprint(
        db: Session,
        fingerprint: str,
    ) -> Incident | None:

        statement = select(Incident).where(
            Incident.grafana_fingerprint == fingerprint,
        )

        return db.scalar(statement)

    @staticmethod
    def update_investigation(
        db: Session,
        incident_id: UUID,
        user_id: UUID,
        status: str,
        investigation_result: dict[str, object] | None,
    ) -> Incident | None:

        statement = select(Incident).where(
            Incident.id == incident_id,
            Incident.user_id == user_id,
        )

        incident = db.scalar(statement)

        if incident is None:
            return None

        incident.status = status
        incident.investigation_result = investigation_result

        db.commit()
        db.refresh(incident)

        return incident

    @staticmethod
    def update_alert_lifecycle(
        db: Session,
        incident_id: UUID,
        alert_status: str,
        resolved_at: datetime | None = None,
    ) -> Incident | None:
        """Update the Grafana alert lifecycle without changing investigation status."""

        incident = db.scalar(
            select(Incident).where(Incident.id == incident_id)
        )

        if incident is None:
            return None

        incident.alert_status = alert_status
        incident.resolved_at = resolved_at

        db.commit()
        db.refresh(incident)

        return incident
