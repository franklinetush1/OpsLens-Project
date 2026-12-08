
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser
from app.database import get_db
from app.models.remediation import Remediation
from app.repositories.incident_repository import IncidentRepository
from app.repositories.remediation_repository import RemediationRepository
from app.schemas.remediation import (
    RemediationDecisionRequest,
    RemediationEventResponse,
    RemediationImplementationRequest,
    RemediationResponse,
    RemediationVerificationRequest,
)
from app.services.remediation_verification_service import (
    RemediationVerificationService,
)


router = APIRouter(
    prefix="/api/v1/incidents/{incident_id}/remediation",
    tags=["Remediation"],
)


def get_owned_incident(
    incident_id: UUID,
    user_id: UUID,
    db: Session,
) -> None:
    incident = IncidentRepository.get_by_id(
        db,
        incident_id,
        user_id,
    )

    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )


def build_remediation_response(
    db: Session,
    remediation: Remediation,
) -> RemediationResponse:
    events = RemediationRepository.get_events(
        db,
        remediation.id,
    )

    return RemediationResponse(
        id=remediation.id,
        incident_id=remediation.incident_id,
        recommendation=remediation.recommendation,
        decision=remediation.decision,
        modified_recommendation=remediation.modified_recommendation,
        status=remediation.status,
        decided_by=remediation.decided_by,
        decided_at=remediation.decided_at,
        implementation_notes=remediation.implementation_notes,
        implemented_by=remediation.implemented_by,
        implemented_at=remediation.implemented_at,
        verification_result=remediation.verification_result,
        created_at=remediation.created_at,
        updated_at=remediation.updated_at,
        events=[
            RemediationEventResponse.model_validate(event)
            for event in events
        ],
    )


@router.post(
    "/decision",
    response_model=RemediationResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_decision(
    incident_id: UUID,
    request: RemediationDecisionRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    get_owned_incident(incident_id, current_user.id, db)

    existing = RemediationRepository.get_by_incident(
        db,
        incident_id,
    )

    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A remediation decision has already been recorded",
        )

    try:
        remediation = RemediationRepository.create(
            db=db,
            incident_id=incident_id,
            recommendation=request.recommendation,
            decision=request.decision,
            modified_recommendation=request.modified_recommendation,
            actor_id=current_user.id,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A remediation decision has already been recorded",
        ) from None

    return build_remediation_response(db, remediation)


@router.post(
    "/implementation",
    response_model=RemediationResponse,
)
def record_implementation(
    incident_id: UUID,
    request: RemediationImplementationRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    get_owned_incident(incident_id, current_user.id, db)

    remediation = RemediationRepository.get_by_incident(
        db,
        incident_id,
    )

    if remediation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No remediation decision has been recorded",
        )

    if remediation.decision == "rejected":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A rejected recommendation cannot be implemented",
        )

    if remediation.implemented_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Implementation has already been recorded",
        )

    remediation = RemediationRepository.record_implementation(
        db=db,
        remediation=remediation,
        actor_id=current_user.id,
        implementation_notes=request.implementation_notes,
        implemented_at=datetime.now(timezone.utc),
    )

    return build_remediation_response(db, remediation)


@router.post(
    "/verify",
    response_model=RemediationResponse,
)
def verify_remediation(
    incident_id: UUID,
    request: RemediationVerificationRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    get_owned_incident(incident_id, current_user.id, db)

    remediation = RemediationRepository.get_by_incident(
        db,
        incident_id,
    )

    if remediation is None or remediation.implemented_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Remediation must be implemented before verification",
        )

    thresholds = request.thresholds.model_dump()

    verification_service = RemediationVerificationService()

    try:
        result = verification_service.verify(
            implemented_at=remediation.implemented_at,
            thresholds=thresholds,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    remediation = RemediationRepository.record_verification(
        db=db,
        remediation=remediation,
        actor_id=current_user.id,
        result=result,
    )

    return build_remediation_response(db, remediation)


@router.get(
    "",
    response_model=RemediationResponse,
)
def get_remediation(
    incident_id: UUID,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    get_owned_incident(incident_id, current_user.id, db)

    remediation = RemediationRepository.get_by_incident(
        db,
        incident_id,
    )

    if remediation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No remediation record found",
        )

    return build_remediation_response(db, remediation)
