from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from turtle import update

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
            product = session.get(Product, product_id)

            if product.stock < 1:
                return f"{buyer}: sold out"

            version_seen = product.version
            both_buyers_ready.wait()  # Both buyers have now read version 1.

            statement = (
                update(Product)
                .where(
                    Product.id == product_id,
                    Product.version == version_seen,
                    Product.stock > 0,
                )
                .values(
                    stock=Product.stock - 1,
                    version=Product.version + 1,
                )
                .returning(Product.id)
            )

            reserved_id = session.execute(statement).scalar_one_or_none()
            session.commit()

            if reserved_id is None:
                return f"{buyer}: reservation failed; refresh and try again"

            return f"{buyer}: purchase accepted"

    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(buy_one, ["Buyer A", "Buyer B"]):
            print(result)

    with Session(engine) as session:
        product = session.get(Product, product_id)
        print(f"Product ID: {product.id}, final stock: {product.stock}")


if __name__ == "__main__":
    run_demo()