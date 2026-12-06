from fastapi import APIRouter
from sqlalchemy.orm import Session
from fastapi import APIRouter, HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import select
from app.models import Cart, CartItem, OutboxEvent, Product
from app.schemas import CartItemQuantity
from app.database import engine
from app.models import Cart
# from app.api.carts import router as 

from app.models import Cart, CartItem, Order, OrderItem, Product
from app.services.inventory import reserve_stock

router = APIRouter(prefix="/carts")


@router.post("", status_code=201)
def create_cart():
    with Session(engine) as session:
        cart = Cart()
        session.add(cart)
        session.commit()
        session.refresh(cart)

        return {"id": cart.id}

@router.put("/{cart_id}/items/{product_id}")
def set_cart_item(cart_id: int, product_id: int, data: CartItemQuantity):
    with Session(engine) as session:
        if session.get(Cart, cart_id) is None:
            raise HTTPException(status_code=404, detail="Cart not found")

        if session.get(Product, product_id) is None:
            raise HTTPException(status_code=404, detail="Product not found")

        statement = insert(CartItem).values(
            cart_id=cart_id,
            product_id=product_id,
            quantity=data.quantity,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[CartItem.cart_id, CartItem.product_id],
            set_={"quantity": data.quantity},
        )

        session.execute(statement)
        session.commit()

        return {
            "cart_id": cart_id,
            "product_id": product_id,
            "quantity": data.quantity,
        }

@router.get("/{cart_id}")
def get_cart(cart_id: int):
    with Session(engine) as session:
        if session.get(Cart, cart_id) is None:
            raise HTTPException(status_code=404, detail="Cart not found")

        statement = (
            select(CartItem.product_id, Product.name, CartItem.quantity)
            .join(Product, CartItem.product_id == Product.id)
            .where(CartItem.cart_id == cart_id)
            .order_by(CartItem.product_id)
        )

        rows = session.execute(statement).mappings().all()
        return {"cart_id": cart_id, "items": [dict(row) for row in rows]}

@router.post("/{cart_id}/checkout", status_code=201)
def checkout(cart_id: int):
    with Session(engine) as session, session.begin():
        cart = session.get(Cart, cart_id, with_for_update=True)
        if cart is None:
            raise HTTPException(status_code=404, detail="Cart not found")

        statement = (
            select(CartItem)
            .where(CartItem.cart_id == cart_id)
            .order_by(CartItem.product_id)
        )
        items = session.scalars(statement).all()

        if not items:
            raise HTTPException(status_code=409, detail="Cart is empty")

        order = Order(cart_id=cart_id, status="pending")
        session.add(order)
        session.flush()

        for item in items:
            if not reserve_stock(session, item.product_id, item.quantity):
                raise HTTPException(
                    status_code=409,
                    detail=f"Insufficient stock for product {item.product_id}",
                )

            unit_price = session.scalar(
                select(Product.price_paise).where(Product.id == item.product_id)
            )

            if unit_price is None:
                raise HTTPException(
                    status_code=409,
                    detail=f"Product {item.product_id} has no price",
                )

            session.add(OrderItem(
                order_id=order.id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price_paise=unit_price,
            ))
            session.delete(item)
            session.add(
                OutboxEvent(
                    order_id=order.id,
                    event_type="send_order_received_email",
                )
            )

        return {"order_id": order.id, "status": order.status}

        # return {"order_id": order.id, "status": order.status}