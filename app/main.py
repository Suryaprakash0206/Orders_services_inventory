from fastapi import FastAPI
from app.api.products import router as products_router
from app.schemas import ProductCreate
from app.api.orders import router as orders_router
from app.api.carts import router as carts_router

app = FastAPI(title="Order and Inventory Service")

app.include_router(products_router)
app.include_router(orders_router)

app.include_router(carts_router)

@app.get("/health")
def check_health():
    return {"status": "ok"}
