from fastapi import APIRouter
from fastapi import APIRouter, HTTPException
from sqlalchemy import select, update
from app.schemas import ProductCreate
from sqlalchemy.orm import Session
from app.schemas import ProductCreate, ProductNameEdit
from app.database import engine
from app.models import Product
router = APIRouter(prefix="/products")

products = [
    {"id": 1, "name": "Keyboard", "stock": 5},
    {"id": 2, "name": "Mouse", "stock": 10},
]

@router.get("")
def list_products():
    with Session(engine) as session:
        statement = select(Product).order_by(Product.id)
        products = session.scalars(statement).all()

        return [
            {"id": product.id, "name": product.name, "stock": product.stock}
            for product in products
        ]

@router.get("/{product_id}")
def get_product(product_id: int):
    with Session(engine) as session:
        product = session.get(Product, product_id)

        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")

        return {
            "id": product.id,
            "name": product.name,
            "stock": product.stock,
            "version": product.version,
        }

@router.post("", status_code=201)
def create_product(data: ProductCreate):
    with Session(engine) as session:
        # product = Product(name=data.name, stock=data.stock)
        product = Product(
                name=data.name,
                stock=data.stock,
                price_paise=data.price_paise,
        )

        session.add(product)
        session.commit()
        session.refresh(product)

        
    return {
        "id": product.id,
        "name": product.name,
        "stock": product.stock,
        "price_paise": product.price_paise,
    }

@router.patch("/{product_id}/name")
def edit_product_name(product_id: int, data: ProductNameEdit):
    with Session(engine) as session, session.begin():
        statement = (
            update(Product)
            .where(
                Product.id == product_id,
                Product.version == data.version,
            )
            .values(name=data.name, version=Product.version + 1)
            .returning(Product.id, Product.name, Product.version)
        )

        row = session.execute(statement).mappings().one_or_none()

        if row is None:
            if session.get(Product, product_id) is None:
                raise HTTPException(status_code=404, detail="Product not found")
            raise HTTPException(
                status_code=409,
                detail="Product has changed. Refresh before editing.",
            )

        return dict(row)