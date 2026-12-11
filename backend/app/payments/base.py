"""Payment provider interface. The app talks to this, never to a vendor SDK directly.

The card details are entered on the provider's hosted checkout page, so they never reach this server.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LineItem:
    name: str
    unit_amount_minor: int  # smallest currency unit, e.g. cents
    quantity: int


@dataclass(frozen=True)
class CheckoutSession:
    id: str
    url: str


@dataclass(frozen=True)
class PaymentEvent:
    type: str
    session_id: str
    payment_status: str | None
    amount_total_minor: int | None
    currency: str | None


class WebhookVerificationError(Exception):
    """The webhook signature is missing, wrong, or stale."""


class PaymentProvider(Protocol):
    name: str

    def create_checkout_session(
        self,
        *,
        order_id: str,
        line_items: list[LineItem],
        currency: str,
        customer_email: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutSession: ...

    def parse_webhook(self, payload: bytes, signature: str | None) -> PaymentEvent:
        """Verify the signature and return the event. Raises WebhookVerificationError."""
        ...
