import datetime

from sqlalchemy import CheckConstraint, DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy import BigInteger
from sqlalchemy import UniqueConstraint

class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("stock >= 0", name="products_stock_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(nullable=False)
    stock: Mapped[int] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(nullable=False, server_default="1")
    price_paise: Mapped[int | None] = mapped_column(nullable=True)

class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(primary_key=True)

class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="cart_items_quantity_positive"),
    )

    cart_id: Mapped[int] = mapped_column(ForeignKey("carts.id"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    quantity: Mapped[int] = mapped_column(nullable=False)

class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'paid', 'shipped', 'cancelled')",
            name="orders_valid_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey("carts.id"))
    status: Mapped[str] = mapped_column(server_default="pending")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="order_items_quantity_positive"),
    )

    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id"), primary_key=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id"), primary_key=True
    )
    quantity: Mapped[int] = mapped_column()
    unit_price_paise: Mapped[int | None] = mapped_column(nullable=True)

class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="payment_amount_nonnegative"),
        CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name="payment_attempt_valid_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(server_default="pending")


class FakeCharge(Base):
    __tablename__ = "fake_charges"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="fake_charge_amount_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    order_id: Mapped[int] = mapped_column()
    amount_paise: Mapped[int] = mapped_column(BigInteger)

class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint("order_id", "event_type", name="uq_order_event_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    event_type: Mapped[str] = mapped_column()
    status: Mapped[str] = mapped_column(server_default="pending")

class BackgroundJob(Base):
    __tablename__ = "background_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("outbox_events.id"), unique=True
    )
    status: Mapped[str] = mapped_column(server_default="pending")
    failure_count: Mapped[int] = mapped_column(
        CheckConstraint("failure_count >= 0"),
        server_default="0",
    )
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

class DemoEmail(Base):
    __tablename__ = "demo_mailbox"

    event_id: Mapped[int] = mapped_column(
        ForeignKey("outbox_events.id"), primary_key=True
    )
    subject: Mapped[str] = mapped_column()
    body: Mapped[str] = mapped_column()

class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger)