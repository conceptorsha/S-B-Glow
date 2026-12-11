import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SLUG_COUNTRY = r"^[A-Z]{2}$"


class AddressIn(BaseModel):
    label: str | None = Field(default=None, max_length=60)
    recipient_name: str = Field(min_length=1, max_length=160)
    line1: str = Field(min_length=1, max_length=200)
    line2: str | None = Field(default=None, max_length=200)
    city: str = Field(min_length=1, max_length=120)
    state_region: str | None = Field(default=None, max_length=120)
    postal_code: str = Field(min_length=1, max_length=20)
    country_code: str = Field(pattern=SLUG_COUNTRY, description="ISO 3166-1 alpha-2, e.g. US")
    phone: str | None = Field(default=None, max_length=30)
    is_default: bool = False


class AddressOut(AddressIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class OrderCreateIn(BaseModel):
    address_id: uuid.UUID
    shipping_method: str = Field(default="standard", min_length=1, max_length=60)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID | None
    product_name: str
    unit_price: Decimal
    quantity: int


class ShippingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recipient_name: str
    line1: str
    line2: str | None
    city: str
    state_region: str | None
    postal_code: str
    country_code: str
    phone: str | None
    shipping_method: str
    carrier: str | None
    tracking_number: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    status: str
    subtotal: Decimal
    shipping_fee: Decimal
    total: Decimal
    items: list[OrderItemOut]
    shipping: ShippingOut | None
    created_at: datetime


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    provider_payment_id: str | None
    amount: Decimal
    currency: str
    status: str
    created_at: datetime


class StatusEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: str | None
    to_status: str
    note: str | None
    created_at: datetime


class OrderDetailOut(OrderOut):
    payments: list[PaymentOut]
    history: list[StatusEventOut]


class OrderCreatedOut(BaseModel):
    order: OrderDetailOut
    checkout_url: str = Field(description="Redirect the customer here to pay on the provider's hosted page.")


class OrderStatusIn(BaseModel):
    status: Literal["shipped", "delivered", "cancelled"]
    carrier: str | None = Field(default=None, max_length=60)
    tracking_number: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=200)
