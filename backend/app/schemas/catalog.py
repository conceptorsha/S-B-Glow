import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=120, pattern=SLUG_PATTERN)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=120, pattern=SLUG_PATTERN)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str


class ImageIn(BaseModel):
    url: HttpUrl
    alt_text: str | None = Field(default=None, max_length=200)
    sort_order: int = Field(default=0, ge=0)


class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    alt_text: str | None
    sort_order: int


class ProductIn(BaseModel):
    category_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=200, pattern=SLUG_PATTERN)
    description: str | None = None
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    is_active: bool = True
    initial_stock: int = Field(default=0, ge=0)


class ProductUpdate(BaseModel):
    category_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(default=None, min_length=1, max_length=200, pattern=SLUG_PATTERN)
    description: str | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    is_active: bool | None = None


class ProductOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    price: Decimal
    is_active: bool
    category: CategoryOut
    images: list[ImageOut]
    in_stock: bool
    created_at: datetime


class InventoryOut(BaseModel):
    product_id: uuid.UUID
    quantity_on_hand: int
    quantity_reserved: int
    available: int


class AdjustmentIn(BaseModel):
    change: int = Field(description="Positive to add stock, negative to remove it. Cannot be 0.")
    note: str | None = Field(default=None, max_length=200)


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID | None
    order_id: uuid.UUID | None
    on_hand_delta: int
    reserved_delta: int
    reason: str
    note: str | None
    created_at: datetime
