
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import Payment
from app.schemas.payment import PaymentCreate


def create_payment(
    payment_data: PaymentCreate,
    database: Session,
) -> Payment:
    payment = Payment(
        reference=f"PAY-{uuid4().hex[:12].upper()}",
        amount=payment_data.amount,
        currency=payment_data.currency.upper(),
        status="completed",
    )

    database.add(payment)
    database.commit()
    database.refresh(payment)

    return payment


def get_payment(
    payment_id: object,
    database: Session,
) -> Payment | None:
    return database.get(Payment, payment_id)
