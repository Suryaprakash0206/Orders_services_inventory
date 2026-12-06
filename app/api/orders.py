from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session
from fastapi import APIRouter, Header, HTTPException
from sqlalchemy.dialects.postgresql import insert
from app.models import Order, OrderItem, OutboxEvent, PaymentAttempt
from app.database import engine
from app.models import Order
from sqlalchemy import select
from app.models import Order, OrderItem
from app.providers.fake_payment import charge, charge_with_timeout
from sqlalchemy import update
from app.models import Product
from app.providers.fake_payment import PaymentDeclined
router = APIRouter(prefix="/orders")


@router.post("/{order_id}/ship")
def ship_order(order_id: int):
    with Session(engine) as session, session.begin():
        order = session.get(Order, order_id, with_for_update=True)

        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")

        if order.status != "paid":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot ship an order with status '{order.status}'",
            )

        order.status = "shipped"
        return {"order_id": order.id, "status": order.status}

@router.get("/{order_id}/total")
def get_order_total(order_id: int):
    with Session(engine) as session:
        if session.get(Order, order_id) is None:
            raise HTTPException(status_code=404, detail="Order not found")

        statement = select(OrderItem).where(OrderItem.order_id == order_id)
        items = session.scalars(statement).all()

        if not items:
            raise HTTPException(status_code=409, detail="Order has no items")

        total_paise = 0
        for item in items:
            if item.unit_price_paise is None:
                raise HTTPException(
                    status_code=409,
                    detail=f"No saved price for product {item.product_id}",
                )

            total_paise += item.quantity * item.unit_price_paise

        return {"order_id": order_id, "total_paise": total_paise}

@router.post("/{order_id}/payment-attempts")
def prepare_payment(order_id: int, idempotency_key: str = Header(min_length=1)):
    with Session(engine) as session, session.begin():
        order = session.get(Order, order_id, with_for_update=True)
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")

        key_lookup = select(PaymentAttempt).where(
            PaymentAttempt.idempotency_key == idempotency_key
        )
        attempt = session.scalar(key_lookup)

        if attempt is None:
            if order.status != "pending":
                raise HTTPException(status_code=409, detail="Order is not pending")

            active_attempt = session.scalar(
                select(PaymentAttempt.id).where(
                    PaymentAttempt.order_id == order_id,
                    PaymentAttempt.status.in_(["pending", "succeeded"]),
                )
            )
            if active_attempt is not None:
                raise HTTPException(
                    status_code=409,
                    detail="This order already has a payment attempt. Reuse its key.",
                )

            items = session.scalars(
                select(OrderItem).where(OrderItem.order_id == order_id)
            ).all()
            if not items or any(item.unit_price_paise is None for item in items):
                raise HTTPException(status_code=409, detail="Order total unavailable")

            amount = sum(item.quantity * item.unit_price_paise for item in items)

            statement = (
                insert(PaymentAttempt)
                .values(
                    order_id=order_id,
                    idempotency_key=idempotency_key,
                    amount_paise=amount,
                )
                .on_conflict_do_nothing(
                    index_elements=[PaymentAttempt.idempotency_key]
                )
            )
            session.execute(statement)
            attempt = session.scalars(key_lookup).one()

        if attempt.order_id != order_id:
            raise HTTPException(status_code=409, detail="Key belongs to another order")

        return {
            "attempt_id": attempt.id,
            "order_id": attempt.order_id,
            "amount_paise": attempt.amount_paise,
            "status": attempt.status,
        }


@router.post("/{order_id}/pay")
def pay_order(
    order_id: int,
    idempotency_key: str = Header(min_length=1),
    simulate_timeout: bool = False,
):
    lookup = select(PaymentAttempt).where(
        PaymentAttempt.order_id == order_id,
        PaymentAttempt.idempotency_key == idempotency_key,
    )

    # Read the amount the shop already calculated for this attempt.
    with Session(engine) as session:
        attempt = session.scalar(lookup)
        if attempt is None:
            raise HTTPException(status_code=404, detail="Prepare this payment first")

        if attempt.status == "succeeded":
            return {"payment_status": "already charged"}

        if attempt.status == "failed":
            raise HTTPException(status_code=402, detail="Payment declined")

        if attempt.status != "pending":
            raise HTTPException(status_code=409, detail="Payment attempt is closed")

        amount = attempt.amount_paise 

    # The provider commits its charge in its own transaction.
    try:
        if simulate_timeout:
            charge_with_timeout(order_id, amount, idempotency_key)
        else:
            charge(order_id, amount, idempotency_key)
    except TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Payment outcome unknown. Retry with the same key.",
        )
    except PaymentDeclined:
        with Session(engine) as session, session.begin():
            order = session.get(Order, order_id, with_for_update=True)
            attempt = session.scalars(lookup.with_for_update()).one()

            if attempt.status == "pending" and order.status == "pending":
                items = session.scalars(
                    select(OrderItem)
                    .where(OrderItem.order_id == order_id)
                    .order_by(OrderItem.product_id)
                ).all()

                for item in items:
                    session.execute(
                        update(Product)
                        .where(Product.id == item.product_id)
                        .values(
                            stock=Product.stock + item.quantity,
                            version=Product.version + 1,
                        )
                    )

                attempt.status = "failed"
                order.status = "cancelled"

            elif attempt.status != "failed":
                raise HTTPException(
                    status_code=409,
                    detail="Payment state has changed",
                )

        raise HTTPException(status_code=402, detail="Payment declined")
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))

    # The provider confirmed this exact payment. Save both shop updates together.
    with Session(engine) as session, session.begin():
        order = session.get(Order, order_id, with_for_update=True)
        attempt = session.scalars(lookup.with_for_update()).one()

        if attempt.status == "succeeded":
            return {"payment_status": "already charged"}

        if order.status != "pending" or attempt.status != "pending":
            raise HTTPException(status_code=409, detail="Payment state has changed")

        attempt.status = "succeeded"
        order.status = "paid"
        session.add(
            OutboxEvent(
                order_id=order.id,
                event_type="generate_invoice",
            )
        )

    return {"payment_status": "succeeded", "order_status": "paid"}


