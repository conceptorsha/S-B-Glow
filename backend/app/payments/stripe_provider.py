import stripe

from app.payments.base import CheckoutSession, LineItem, PaymentEvent, WebhookVerificationError


class StripeProvider:
    """Stripe Checkout (hosted page). Payment confirmation comes from signed webhooks only."""

    name = "stripe"

    def __init__(self, api_key: str, webhook_secret: str):
        self._client = stripe.StripeClient(api_key)
        self._webhook_secret = webhook_secret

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
    ) -> CheckoutSession:
        session = self._client.v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "line_items": [
                    {
                        "quantity": item.quantity,
                        "price_data": {
                            "currency": currency.lower(),
                            "unit_amount": item.unit_amount_minor,
                            "product_data": {"name": item.name},
                        },
                    }
                    for item in line_items
                ],
                "client_reference_id": order_id,
                "metadata": {"order_id": order_id},
                "customer_email": customer_email,
                "success_url": success_url,
                "cancel_url": cancel_url,
            },
            options={"idempotency_key": idempotency_key},
        )
        return CheckoutSession(id=session.id, url=session.url)

    def parse_webhook(self, payload: bytes, signature: str | None) -> PaymentEvent:
        if not signature:
            raise WebhookVerificationError("Missing Stripe-Signature header")
        try:
            event = stripe.Webhook.construct_event(payload, signature, self._webhook_secret)
        except (ValueError, stripe.SignatureVerificationError) as exc:
            raise WebhookVerificationError("Invalid webhook signature") from exc

        obj = event["data"]["object"]
        return PaymentEvent(
            type=event["type"],
            session_id=obj["id"],
            payment_status=obj.get("payment_status"),
            amount_total_minor=obj.get("amount_total"),
            currency=obj.get("currency"),
        )
