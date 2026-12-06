from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import DBAPIError
from app.database import engine
from app.models import Product


def run_demo():
    with Session(engine) as session, session.begin():
        a = Product(name="Write skew demo - warehouse A", stock=1)
        b = Product(name="Write skew demo - warehouse B", stock=1)
        session.add_all([a, b])
        session.flush()
        warehouse_ids = [a.id, b.id]

    demo_engine = engine.execution_options(isolation_level="SERIALIZABLE")
    both_checked = Barrier(2)

    total_query = select(func.sum(Product.stock)).where(
        Product.id.in_(warehouse_ids)
    )

    def take_one(warehouse_id):
        try:
            with Session(demo_engine) as session, session.begin():
                total_seen = session.scalar(total_query)
                both_checked.wait(timeout=15)

                if total_seen <= 1:
                    return f"Warehouse {warehouse_id}: kept the emergency keyboard"

                warehouse = session.get(Product, warehouse_id)
                warehouse.stock -= 1

            return f"Warehouse {warehouse_id}: saw {total_seen}, took one"

        except DBAPIError as error:
            details = error.orig.args[0]
            if isinstance(details, dict) and details.get("C") == "40001":
                return f"Warehouse {warehouse_id}: serialization failure, rolled back"
            raise

    with ThreadPoolExecutor(max_workers=2) as pool:
        for message in pool.map(take_one, warehouse_ids):
            print(message)

    with Session(engine) as session:
        print("Final combined stock:", session.scalar(total_query))


if __name__ == "__main__":
    run_demo()