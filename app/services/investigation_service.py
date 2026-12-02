
import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.incident import Incident
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import InvestigationResult


logger = logging.getLogger(__name__)


def analyze_incident(incident: Incident) -> InvestigationResult:
    """Analyze incident logs using predefined failure patterns."""

    searchable_text = " ".join(
        [incident.description, *incident.logs]
    ).casefold()

    hikari_keywords = (
        "hikari",
        "active connections",
        "connection pool",
        "unable to acquire database connection",
        "connection unavailable",
    )

    if any(keyword in searchable_text for keyword in hikari_keywords):
        evidence = [
            log
            for log in incident.logs
            if any(
                keyword in log.casefold()
                for keyword in hikari_keywords
            )
        ]

        return InvestigationResult(
            root_cause="Database connection pool exhaustion",
            confidence=0.85,
            evidence=evidence,
            recommendations=[
                "Inspect database connection pool configuration.",
                "Check whether connections are being released correctly.",
                "Review database query duration and connection usage.",
                "Check database capacity and connection limits.",
            ],
        )

    return InvestigationResult(
        root_cause="Insufficient evidence to identify a root cause",
        confidence=0.2,
        evidence=[],
        recommendations=[
            "Collect additional application logs around the incident.",
            "Inspect service metrics such as error rate and response latency.",
            "Check recent deployments and configuration changes.",
        ],
    )


def investigate_incident(
    incident_id: UUID,
    user_id: UUID,
) -> None:
    """Run an investigation in an independent database session."""

    db: Session = SessionLocal()

    try:
        incident = IncidentRepository.get_by_id(
            db,
            incident_id,
            user_id,
        )

        if incident is None:
            logger.warning(
                "Incident %s was not found for investigation",
                incident_id,
            )
            return

        IncidentRepository.update_investigation(
            db,
            incident_id,
            user_id,
            "investigating",
            None,
        )

        result = analyze_incident(incident)

        IncidentRepository.update_investigation(
            db,
            incident_id,
            user_id,
            "completed",
            result.model_dump(mode="json"),
        )

    except Exception:
        db.rollback()

        logger.exception(
            "Investigation failed for incident %s",
            incident_id,
        )

        try:
            IncidentRepository.update_investigation(
                db,
                incident_id,
                user_id,
                "failed",
                None,
            )
        except Exception:
            db.rollback()
            logger.exception(
                "Could not update failed status for incident %s",
                incident_id,
            )

    finally:
        db.close()
