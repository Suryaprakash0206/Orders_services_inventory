from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import engine
from app.models import FakeCharge

class PaymentDeclined(Exception):
    pass

def charge(order_id: int, amount_paise: int, idempotency_key: str) -> dict:
    
    if idempotency_key.startswith("demo-decline-"):
        raise PaymentDeclined("The fake provider declined this payment.")
    
    with Session(engine) as session, session.begin():
        statement = (
            insert(FakeCharge)
            .values(
                order_id=order_id,
                amount_paise=amount_paise,
                idempotency_key=idempotency_key,
            )
            .on_conflict_do_nothing()
            .returning(FakeCharge.id)
        )

        new_charge_id = session.execute(statement).scalar_one_or_none()

        if new_charge_id is not None:
            return {"status": "charged", "charge_id": new_charge_id}

        saved_charge = session.scalar(
            select(FakeCharge).where(
                FakeCharge.idempotency_key == idempotency_key
            )
        )

        if saved_charge is None:
            raise ValueError("This order was already charged using a different key.")

        if (
            saved_charge.order_id != order_id
            or saved_charge.amount_paise != amount_paise
        ):
            raise ValueError("This key was already used for a different payment.")

        return {"status": "already charged"}

def charge_with_timeout(
    order_id: int, amount_paise: int, idempotency_key: str
) -> dict:
    result = charge(order_id, amount_paise, idempotency_key)

    if result["status"] == "charged":
        raise TimeoutError("The provider response timed out.")

    return result