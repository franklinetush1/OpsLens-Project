
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.remediation import Remediation, RemediationEvent
from fastapi.encoders import jsonable_encoder

class RemediationRepository:

    @staticmethod
    def get_by_incident(
        db: Session,
        incident_id: UUID,
    ) -> Remediation | None:
        statement = select(Remediation).where(
            Remediation.incident_id == incident_id
        )
        return db.scalar(statement)

    @staticmethod
    def create(
        db: Session,
        incident_id: UUID,
        recommendation: str,
        decision: str,
        modified_recommendation: str | None,
        actor_id: UUID,
    ) -> Remediation:
        initial_status = (
            "rejected" if decision == "rejected" else "accepted"
        )

        remediation = Remediation(
            incident_id=incident_id,
            recommendation=recommendation,
            decision=decision,
            modified_recommendation=modified_recommendation,
            status=initial_status,
            decided_by=actor_id,
        )

        db.add(remediation)
        db.flush()

        RemediationRepository.add_event(
            db=db,
            remediation=remediation,
            actor_id=actor_id,
            event_type="decision_recorded",
            details={
                "decision": decision,
                "recommendation": recommendation,
                "modified_recommendation": modified_recommendation,
            },
        )

        db.commit()
        db.refresh(remediation)
        return remediation

    @staticmethod
    def record_implementation(
        db: Session,
        remediation: Remediation,
        actor_id: UUID,
        implementation_notes: str,
        implemented_at: datetime,
    ) -> Remediation:
        remediation.implementation_notes = implementation_notes
        remediation.implemented_by = actor_id
        remediation.implemented_at = implemented_at
        remediation.status = "implemented"
        remediation.verification_result = None

        RemediationRepository.add_event(
            db=db,
            remediation=remediation,
            actor_id=actor_id,
            event_type="implementation_recorded",
            details={
                "implementation_notes": implementation_notes,
                "implemented_at": implemented_at.isoformat(),
            },
        )

        db.commit()
        db.refresh(remediation)
        return remediation

    @staticmethod
    def record_verification(
        db: Session,
        remediation: Remediation,
        actor_id: UUID,
        result: dict[str, object],
    ) -> Remediation:
        json_compatible_result = jsonable_encoder(result)

        outcome = result["outcome"]

        remediation.verification_result = json_compatible_result
        remediation.status = str(outcome)

        RemediationRepository.add_event(
            db=db,
            remediation=remediation,
            actor_id=actor_id,
            event_type="verification_completed",
            details=json_compatible_result,
        )

        db.commit()
        db.refresh(remediation)
        return remediation

    @staticmethod
    def add_event(
        db: Session,
        remediation: Remediation,
        actor_id: UUID,
        event_type: str,
        details: dict[str, object],
    ) -> RemediationEvent:
        event = RemediationEvent(
            remediation_id=remediation.id,
            actor_id=actor_id,
            event_type=event_type,
            details=details,
            created_at=datetime.now(timezone.utc),
        )
        db.add(event)
        db.flush()
        return event

    @staticmethod
    def get_events(
        db: Session,
        remediation_id: UUID,
    ) -> list[RemediationEvent]:
        statement = (
            select(RemediationEvent)
            .where(RemediationEvent.remediation_id == remediation_id)
            .order_by(RemediationEvent.created_at.asc())
        )
        return list(db.scalars(statement).all())
