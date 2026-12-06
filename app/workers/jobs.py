import os

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import engine
from app.models import BackgroundJob, DemoEmail, Invoice, OutboxEvent, PaymentAttempt
from datetime import timedelta
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

def process_one_email():
    with Session(engine) as session, session.begin():
        statement = (
            select(BackgroundJob, OutboxEvent)
            .join(OutboxEvent, BackgroundJob.event_id == OutboxEvent.id)
            .where(
                BackgroundJob.status == "pending",
                OutboxEvent.event_type == "send_order_received_email",
            )
            .order_by(BackgroundJob.id)
            .limit(1)
            .with_for_update(of=BackgroundJob, skip_locked=True)
        )

        row = session.execute(statement).one_or_none()
        if row is None:
            return "No pending email job available"

        job, event = row

        email = (
            insert(DemoEmail)
            .values(
                event_id=event.id,
                subject=f"Order #{event.order_id} received",
                body=f"We received your order #{event.order_id}.",
            )
            .on_conflict_do_nothing(index_elements=[DemoEmail.event_id])
        )
        session.execute(email)

        if os.getenv("PAUSE_EMAIL_WORKER") == "1":
            input(f"Email inserted for order {event.order_id}. Press Ctrl+C now: ")

        job.status = "completed"

        return f"Completed email job {job.id} for order {event.order_id}"

def process_one_invoice(simulate_failure: bool = False):
    with Session(engine) as session, session.begin():
        statement = (
            select(BackgroundJob, OutboxEvent)
            .join(OutboxEvent, BackgroundJob.event_id == OutboxEvent.id)
            .where(
                BackgroundJob.status == "pending",
                BackgroundJob.next_attempt_at <= func.now(),
                OutboxEvent.event_type == "generate_invoice",
            )
            .order_by(BackgroundJob.id)
            .limit(1)
            .with_for_update(of=BackgroundJob, skip_locked=True)
        )

        row = session.execute(statement).one_or_none()
        if row is None:
            return "No invoice job ready to run"

        job, event = row

        try:
            with session.begin_nested():
                if simulate_failure:
                    raise TimeoutError("Simulated invoice generation timeout")

                amount = session.scalars(
                    select(PaymentAttempt.amount_paise).where(
                        PaymentAttempt.order_id == event.order_id,
                        PaymentAttempt.status == "succeeded",
                    )
                ).one()

                create_invoice = (
                    insert(Invoice)
                    .values(order_id=event.order_id, amount_paise=amount)
                    .on_conflict_do_nothing(index_elements=[Invoice.order_id])
                )
                session.execute(create_invoice)

        except (TimeoutError, SQLAlchemyError) as error:
            job.failure_count += 1

            if job.failure_count >= 3:
                job.status = "dead_letter"
                return (
                    f"Invoice job {job.id} moved to dead_letter after "
                    f"{job.failure_count} failures: {type(error).__name__}"
                )

            delay = 10 * 2 ** (job.failure_count - 1)
            job.next_attempt_at = func.now() + timedelta(seconds=delay)
            return f"Invoice job {job.id} failed. Retry in {delay}s."

        job.status = "completed"
        return f"Completed invoice job {job.id} for order {event.order_id}"
if __name__ == "__main__":
    print(process_one_email())
    print(process_one_invoice())