from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.database import engine
from app.models import Product


def run_demo():
    with Session(engine) as session, session.begin():
        a = Product(name="Deadlock demo - warehouse A", stock=5)
        b = Product(name="Deadlock demo - warehouse B", stock=5)
        session.add_all([a, b])
        session.flush()
        a_id, b_id = a.id, b.id

    both_sources_locked = Barrier(2)

    def transfer(source_id, destination_id):
        ready_to_start=Barrier(2)

        with Session(engine) as session, session.begin():
            locked = {}
            for warehouse_id in sorted([source_id, destination_id]):
                locked[warehouse_id] = session.get(
                    Product, warehouse_id, with_for_update=True
                )

            source = locked[source_id]
            destination = locked[destination_id]

            if source.stock < 1:
                return f"{source_id} -> {destination_id}: insufficient stock"

            source.stock -= 1
            destination.stock += 1

        return f"{source_id} -> {destination_id}: committed"

        # except DBAPIError as error:
        #     # pg8000 puts PostgreSQL's error fields in a dictionary.
        #     details = error.orig.args[0]
        #     if isinstance(details, dict) and details.get("C") == "40P01":
        #         return f"{source_id} -> {destination_id}: deadlock, rolled back"
        #     raise

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(transfer, a_id, b_id)
        second = pool.submit(transfer, b_id, a_id)
        print(first.result())
        print(second.result())

    with Session(engine) as session:
        print("Warehouse A:", session.get(Product, a_id).stock)
        print("Warehouse B:", session.get(Product, b_id).stock)


if __name__ == "__main__":
    run_demo()