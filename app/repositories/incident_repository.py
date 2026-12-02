
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.schemas.incident import IncidentCreate


class IncidentRepository:

    @staticmethod
    def create(db: Session, incident_data: IncidentCreate) -> Incident:

        new_incident = Incident(
            title=incident_data.title,
            description=incident_data.description,
            service_name=incident_data.service_name,
            severity=incident_data.severity,
            logs=incident_data.logs
        )

        db.add(new_incident)
        db.commit()
        db.refresh(new_incident)

        return new_incident

    @staticmethod
    def get_all(db: Session) -> list[Incident]:

        return (
            db.query(Incident)
            .order_by(Incident.created_at.desc())
            .all()
        )

    @staticmethod
    def get_by_id(db: Session, incident_id: UUID) -> Incident | None:

        return (
            db.query(Incident)
            .filter(Incident.id == incident_id)
            .first()
        )
