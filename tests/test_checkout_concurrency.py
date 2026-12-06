from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.main import app
from app.models import Cart, CartItem, Order, Product


def test_20_checkouts_for_5_keyboards():
    # Give each buyer a separate cart containing one of the same keyboard.
    with Session(engine) as session, session.begin():
        product = Product(name="Checkout test keyboard", stock=5, price_paise=49900)
        carts = [Cart() for _ in range(20)]
        session.add(product)
        session.add_all(carts)
        session.flush()

        product_id = product.id
        cart_ids = [cart.id for cart in carts]

        for cart_id in cart_ids:
            session.add(CartItem(cart_id=cart_id, product_id=product_id, quantity=1))

    # The setup transaction has committed, so every checkout can see its cart.
    ready = Barrier(20)

    def checkout(cart_id):
        with TestClient(app) as client:
            ready.wait(timeout=30)
            response = client.post(f"/carts/{cart_id}/checkout")
            return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(checkout, cart_ids))

    successes = [body for code, body in results if code == 201]
    conflicts = [body for code, body in results if code == 409]

    assert len(successes) == 5, results
    assert len(conflicts) == 15, results
    assert all(
        body["detail"] == f"Insufficient stock for product {product_id}"
        for body in conflicts
    )

    # Compare the successful API responses with committed database rows.
    with Session(engine) as session:
        saved_orders = session.scalars(
            select(Order).where(Order.cart_id.in_(cart_ids))
        ).all()

        assert session.get(Product, product_id).stock == 0
        assert len(saved_orders) == 5
        assert {order.id for order in saved_orders} == {
            body["order_id"] for body in successes
        }