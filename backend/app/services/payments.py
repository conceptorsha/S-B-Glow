import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import BadRequestError
from app.models import Order, Payment
from app.payments.base import PaymentEvent, PaymentProvider
from app.services.orders import change_status, mark_paid

logger = logging.getLogger(__name__)

CHECKOUT_COMPLETED = "checkout.session.completed"
CHECKOUT_FAILED_EVENTS = {"checkout.session.expired", "checkout.session.async_payment_failed"}


def handle_webhook(
    db: Session, provider: PaymentProvider, payload: bytes, signature: str | None
) -> str:
    """Apply a verified provider event to the matching payment and order.

    Returns a short label describing what happened. Unknown or repeated events are
    accepted (returning 200 tells the provider not to resend them) and change nothing.
    Raises WebhookVerificationError (mapped to 400) if the signature is bad.
    """
    event = provider.parse_webhook(payload, signature)
    if event.type not in {CHECKOUT_COMPLETED, *CHECKOUT_FAILED_EVENTS}:
        return "ignored"

    payment = db.scalar(
        select(Payment).where(Payment.provider_payment_id == event.session_id).with_for_update()
    )
    if payment is None:
        logger.warning("Webhook for unknown checkout session %s", event.session_id)
        return "unknown_session"
    order = db.scalar(select(Order).where(Order.id == payment.order_id).with_for_update())

    if payment.status != "pending":
        return "already_processed"

    if event.type == CHECKOUT_COMPLETED:
        return _handle_completed(db, payment, order, event)
    return _handle_failed(db, payment, order)


def _handle_completed(db: Session, payment: Payment, order: Order, event: PaymentEvent) -> str:
    expected_minor = int(payment.amount * 100)
    matches = (
        event.payment_status == "paid"
        and event.amount_total_minor == expected_minor
        and (event.currency or "").upper() == payment.currency
    )
    if not matches:
        # Never trust the redirect or the event alone: the amount must equal what we charged.
        logger.error(
            "Checkout %s does not match payment %s (status=%s, amount=%s, currency=%s)",
            event.session_id,
            payment.id,
            event.payment_status,
            event.amount_total_minor,
            event.currency,
        )
        raise BadRequestError("Payment does not match the order")

    payment.status = "succeeded"
    if order.status == "pending":
        mark_paid(db, order)
        db.commit()
        return "paid"

    # The order was cancelled while the checkout was open. The stock was already released,
    # so the money needs a manual refund. Refunds are not implemented yet.
    db.commit()
    logger.error("Payment %s succeeded for %s order %s; refund needed", payment.id, order.status, order.id)
    return "paid_after_cancel"


def _handle_failed(db: Session, payment: Payment, order: Order) -> str:
    payment.status = "failed"
    if order.status == "pending":
        change_status(db, order, "cancelled", note="Checkout was not completed")
    else:
        db.commit()
    return "failed"
