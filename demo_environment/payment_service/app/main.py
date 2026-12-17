
from contextlib import asynccontextmanager
from collections.abc import Generator
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.schemas.payment import PaymentCreate, PaymentResponse
from app.services.payment_service import create_payment, get_payment
from app.telemetry import configure_telemetry, instrument_application
import asyncio
import os

from fastapi.responses import JSONResponse

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

configure_telemetry()

app = FastAPI(
    title="OpsLens Synthetic Payment Service",
    version="0.1.0",
    lifespan=lifespan,
)

instrument_application(app)

def get_database() -> Generator[Session, None, None]:
    database = SessionLocal()

    try:
        yield database
    finally:
        database.close()


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "healthy"}


@app.post(
    "/payments",
    response_model=PaymentResponse,
    status_code=201,
)
def submit_payment(
    payment_data: PaymentCreate,
    database: Session = Depends(get_database),
) -> PaymentResponse:
    payment = create_payment(payment_data, database)
    return PaymentResponse.model_validate(payment)


@app.get(
    "/payments/{payment_id}",
    response_model=PaymentResponse,
)
def retrieve_payment(
    payment_id: UUID,
    database: Session = Depends(get_database),
) -> PaymentResponse:
    payment = get_payment(payment_id, database)

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    return PaymentResponse.model_validate(payment)


from opentelemetry import metrics

def require_demo_mode() -> None:
    demo_mode = os.getenv("DEMO_MODE", "false").lower() == "true"

    if not demo_mode:
        raise HTTPException(
            status_code=404,
            detail="Demo endpoints are disabled.",
        )


@app.get("/demo/faults/http-500")
async def simulate_http_500() -> JSONResponse:
    require_demo_mode()

    return JSONResponse(
        status_code=500,
        content={
            "error": "simulated_payment_failure",
            "message": "This is a deliberate demo failure.",
        },
    )


@app.get("/demo/faults/slow")
async def simulate_slow_request() -> dict[str, str]:
    require_demo_mode()

    await asyncio.sleep(3)

    return {
        "status": "completed",
        "message": "Simulated slow payment-service response.",
    }

@app.get("/debug/metrics")
def debug_metrics() -> dict[str, str]:
    provider = metrics.get_meter_provider()

    return {
        "provider": type(provider).__name__,
        "service": "payment-service",
    }