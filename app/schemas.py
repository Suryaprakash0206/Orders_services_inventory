from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    name: str = Field(min_length=1)
    stock: int = Field(ge=0)
    price_paise: int = Field(ge=0, strict=True)

class ProductResponse(ProductCreate):
    id: int

class CartItemQuantity(BaseModel):
    quantity: int = Field(gt=0)

class ProductNameEdit(BaseModel):
    name: str = Field(min_length=1)
    version: int = Field(ge=1)