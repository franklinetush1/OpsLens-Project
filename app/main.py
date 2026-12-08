
from uuid import UUID
from dotenv import load_dotenv

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    status,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import router as auth_router
from app.api.dependencies import CurrentUser
from app.database import get_db
from app.repositories.incident_repository import IncidentRepository
from app.repositories.user_repository import UserRepository
from app.schemas.incident import IncidentCreate, IncidentResponse
from app.schemas.user import UserCreate, UserResponse
from app.services.investigation_service import investigate_incident
from app.api.grafana_webhook import router as grafana_webhook_router
from app.api.remediation import router as remediation_router

load_dotenv()

app = FastAPI(
    title="OpsLens",
    description="AI-powered backend incident investigation system",
    version="0.3.0",
)

app.include_router(auth_router)
app.include_router(grafana_webhook_router)
app.include_router(auth_router)
app.include_router(grafana_webhook_router)
app.include_router(remediation_router)

@app.get("/")
def root() -> dict[str, str]:
    return {
        "message": "Welcome to OpsLens",
        "status": "running",
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "healthy"}


@app.post(
    "/api/v1/incidents",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_incident(
    incident: IncidentCreate,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> IncidentResponse:
    new_incident = IncidentRepository.create(
        db,
        incident,
        current_user.id,
    )

    background_tasks.add_task(
        investigate_incident,
        new_incident.id,
        current_user.id,
    )

    return new_incident


@app.get(
    "/api/v1/incidents",
    response_model=list[IncidentResponse],
)
def get_incidents(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> list[IncidentResponse]:
    incidents = IncidentRepository.get_all(db, current_user.id)

    return [
        IncidentResponse.model_validate(incident)
        for incident in incidents
    ]


@app.get(
    "/api/v1/incidents/{incident_id}",
    response_model=IncidentResponse,
)
def get_incident(
    incident_id: UUID,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> IncidentResponse:
    incident = IncidentRepository.get_by_id(
        db,
        incident_id,
        current_user.id,
    )

    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )

    return incident


@app.post(
    "/api/v1/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
) -> UserResponse:
    existing_user = UserRepository.get_by_email(
        db,
        str(user_data.email),
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    try:
        return UserRepository.create(db, user_data)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None
