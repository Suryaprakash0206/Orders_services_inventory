from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import engine
from app.models import BackgroundJob, OutboxEvent


def publish_one():
    with Session(engine) as session, session.begin():
        statement = (
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending")
            .order_by(OutboxEvent.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        event = session.scalar(statement)

        if event is None:
            return "No pending event available"

        create_job = (
            insert(BackgroundJob)
            .values(event_id=event.id)
            .on_conflict_do_nothing(index_elements=[BackgroundJob.event_id])
        )
        session.execute(create_job)
        event.status = "published"

        return f"Published event {event.id} for order {event.order_id}"


if __name__ == "__main__":
    print(publish_one())