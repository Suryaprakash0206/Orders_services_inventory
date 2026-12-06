from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Product


def reserve_stock(session: Session, product_id: int, quantity: int) -> bool:
    if quantity <= 0:
        raise ValueError("Quantity must be positive")

    statement = (
        update(Product)
        .where(Product.id == product_id, Product.stock >= quantity)
        .values(
            stock=Product.stock - quantity,
            version=Product.version + 1,
        )
        .returning(Product.id)
    )

    reserved_id = session.execute(statement).scalar_one_or_none()
    return reserved_id is not None