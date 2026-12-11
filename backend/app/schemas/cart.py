import uuid
from decimal import Decimal

from pydantic import BaseModel, Field

MAX_LINE_QUANTITY = 1000


class CartItemIn(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(ge=1, le=MAX_LINE_QUANTITY)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=MAX_LINE_QUANTITY)


class CartLineOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal
    is_available: bool = Field(description="False if the product was deactivated after it was added.")


class CartOut(BaseModel):
    items: list[CartLineOut]
    item_count: int
    subtotal: Decimal
