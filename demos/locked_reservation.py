from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from turtle import update
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.models import Product


def run_demo():
    with Session(engine) as session:
        product = Product(name="Demo - last keyboard", stock=1)
        session.add(product)
        session.commit()
        product_id = product.id

    both_buyers_ready = Barrier(2)

    # def buy_one(buyer):
    #     with Session(engine) as session:
    #         product = session.get(Product, product_id)

    #         if product.stock < 1:
    #             return f"{buyer}: sold out"

    #         both_buyers_ready.wait()  # Both have read stock = 1.
    #         product.stock -= 1
    #         session.commit()
    #         return f"{buyer}: purchase accepted"

    def buy_one(buyer):
        with Session(engine) as session:
            both_buyers_ready.wait()

            statement = (
                select(Product)
                .where(Product.id == product_id)
                .with_for_update()
            )
            product = session.execute(statement).scalar_one()

            if product.stock < 1:
                return f"{buyer}: sold out"

            product.stock -= 1
            session.commit()
            return f"{buyer}: purchase accepted"

    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(buy_one, ["Buyer A", "Buyer B"]):
            print(result)

    with Session(engine) as session:
        product = session.get(Product, product_id)
        print(f"Product ID: {product.id}, final stock: {product.stock}")


if __name__ == "__main__":
    run_demo()