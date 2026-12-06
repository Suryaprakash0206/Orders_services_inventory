from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy.orm import Session

from app.database import engine
from app.models import Product
from app.services.inventory import reserve_stock


def test_20_buyers_compete_for_5_keyboards():
    with Session(engine) as session:
        product = Product(name="Concurrency test keyboard", stock=5)
        session.add(product)
        session.commit()
        product_id = product.id

    start = Barrier(20)

    def buy_one():
        start.wait(timeout=30)
        with Session(engine) as session:
            reserved = reserve_stock(session, product_id, quantity=1)
            session.commit()
            return reserved

    try:
        with ThreadPoolExecutor(max_workers=20) as pool:
            attempts = [pool.submit(buy_one) for _ in range(20)]
            results = [attempt.result() for attempt in attempts]

        with Session(engine) as session:
            final_stock = session.get(Product, product_id).stock

        assert results.count(True) == 5
        assert results.count(False) == 15
        assert final_stock == 0

    finally:
        with Session(engine) as session:
            session.delete(session.get(Product, product_id))
            session.commit()