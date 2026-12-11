import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.errors import ConflictError, NotFoundError, PaymentProviderError, UnprocessableError
from app.models import (
    Address,
    Cart,
    CartItem,
    Inventory,
    Order,
    OrderItem,
    OrderStatusEvent,
    Payment,
    ShippingInformation,
    User,
)
from app.payments.base import CheckoutSession, LineItem, PaymentProvider
from app.schemas.orders import OrderCreateIn, OrderStatusIn
from app.services.inventory import available, lock_inventory, record_movement

# Order status machine. "paid" is only reached through the payment webhook.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"cancelled"},
    "paid": {"shipped"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def _order_query():
    return select(Order).options(
        selectinload(Order.items),
        selectinload(Order.shipping),
        selectinload(Order.payments),
        selectinload(Order.status_events),
    )


# --- Reads ---------------------------------------------------------------------


def get_order(db: Session, order_id: uuid.UUID, user: User) -> Order:
    """Customers see only their own orders. Admins see any order. Others get 404, not 403."""
    order = db.scalar(_order_query().where(Order.id == order_id))
    if order is None or (order.user_id != user.id and not user.is_admin):
        raise NotFoundError("Order not found")
    return order


def list_customer_orders(db: Session, user: User, limit: int, offset: int) -> tuple[list[Order], int]:
    return _list(db, [Order.user_id == user.id], limit, offset)


def list_all_orders(
    db: Session, status: str | None, limit: int, offset: int
) -> tuple[list[Order], int]:
    filters = [Order.status == status] if status else []
    return _list(db, filters, limit, offset)


def _list(db: Session, filters: list, limit: int, offset: int) -> tuple[list[Order], int]:
    total = db.scalar(select(func.count(Order.id)).where(*filters))
    rows = db.scalars(
        _order_query().where(*filters).order_by(Order.created_at.desc(), Order.id).limit(limit).offset(offset)
    ).all()
    return list(rows), total or 0


# --- Create --------------------------------------------------------------------


def create_order(
    db: Session, user: User, data: OrderCreateIn, provider: PaymentProvider
) -> tuple[Order, CheckoutSession]:
    """Turn the cart into a pending order, reserve the stock, and open a hosted checkout session.

    Everything happens in one transaction. If the provider call fails, nothing is saved.
    """
    settings = get_settings()

    address = db.scalar(
        select(Address).where(Address.id == data.address_id, Address.user_id == user.id)
    )
    if address is None:
        raise NotFoundError("Address not found")

    cart = db.scalar(
        select(Cart)
        .where(Cart.user_id == user.id)
        .options(selectinload(Cart.items).selectinload(CartItem.product))
    )
    cart_items = list(cart.items) if cart else []
    if not cart_items:
        raise UnprocessableError("Your cart is empty")

    inventories = lock_inventory(db, [item.product_id for item in cart_items])
    subtotal = 0
    for item in cart_items:
        product = item.product
        if not product.is_active:
            raise ConflictError(f"'{product.name}' is no longer available")
        inventory = inventories.get(item.product_id)
        in_stock = available(inventory) if inventory else 0
        if item.quantity > in_stock:
            raise ConflictError(f"Only {max(in_stock, 0)} unit(s) of '{product.name}' are in stock")
        subtotal += product.price * item.quantity

    shipping_fee = settings.shipping_fee
    order = Order(
        user_id=user.id,
        status="pending",
        subtotal=subtotal,
        shipping_fee=shipping_fee,
        total=subtotal + shipping_fee,
        items=[
            OrderItem(
                product_id=item.product_id,
                product_name=item.product.name,
                unit_price=item.product.price,
                quantity=item.quantity,
            )
            for item in cart_items
        ],
        shipping=ShippingInformation(
            recipient_name=address.recipient_name,
            line1=address.line1,
            line2=address.line2,
            city=address.city,
            state_region=address.state_region,
            postal_code=address.postal_code,
            country_code=address.country_code,
            phone=address.phone,
            shipping_method=data.shipping_method,
        ),
        status_events=[OrderStatusEvent(from_status=None, to_status="pending")],
    )
    db.add(order)
    db.flush()

    for item in cart_items:
        inventories[item.product_id].quantity_reserved += item.quantity
        record_movement(
            db,
            product_id=item.product_id,
            order_id=order.id,
            reason="reservation",
            reserved_delta=item.quantity,
            note="Reserved for pending order",
        )

    payment = Payment(
        order_id=order.id,
        provider=provider.name,
        amount=order.total,
        currency=settings.currency.upper(),
        status="pending",
    )
    db.add(payment)
    db.flush()

    line_items = [
        LineItem(
            name=item.product.name,
            unit_amount_minor=int(item.product.price * 100),
            quantity=item.quantity,
        )
        for item in cart_items
    ]
    if shipping_fee > 0:
        line_items.append(
            LineItem(
                name=f"Shipping ({data.shipping_method})",
                unit_amount_minor=int(shipping_fee * 100),
                quantity=1,
            )
        )

    frontend = settings.frontend_url.rstrip("/")
    try:
        session = provider.create_checkout_session(
            order_id=str(order.id),
            line_items=line_items,
            currency=settings.currency,
            customer_email=user.email,
            success_url=f"{frontend}/orders/{order.id}?payment=success",
            cancel_url=f"{frontend}/orders/{order.id}?payment=cancelled",
            idempotency_key=f"checkout-{order.id}",
        )
    except Exception as exc:
        db.rollback()
        raise PaymentProviderError("Could not start checkout with the payment provider") from exc

    payment.provider_payment_id = session.id
    for item in cart_items:
        db.delete(item)
    db.commit()
    return get_order(db, order.id, user), session


# --- Lifecycle -----------------------------------------------------------------


def cancel_by_customer(db: Session, order: Order, user: User) -> Order:
    if order.status != "pending":
        raise ConflictError("Only pending orders can be cancelled. Contact support for paid orders.")
    change_status(db, order, "cancelled", note="Cancelled by customer")
    return get_order(db, order.id, user)


def admin_update_status(db: Session, order: Order, admin: User, data: OrderStatusIn) -> Order:
    change_status(
        db,
        order,
        data.status,
        note=data.note,
        carrier=data.carrier,
        tracking_number=data.tracking_number,
    )
    return get_order(db, order.id, admin)


def change_status(
    db: Session,
    order: Order,
    to_status: str,
    *,
    note: str | None = None,
    carrier: str | None = None,
    tracking_number: str | None = None,
) -> None:
    """Move an order to a new status, enforcing ALLOWED_TRANSITIONS. Caller commits."""
    if to_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise ConflictError(f"Cannot change an order from '{order.status}' to '{to_status}'")

    previous = order.status
    order.status = to_status
    order.status_events.append(
        OrderStatusEvent(from_status=previous, to_status=to_status, note=note)
    )

    if to_status == "cancelled":
        release_reservation(db, order)
        for payment in order.payments:
            if payment.status == "pending":
                payment.status = "failed"
    elif to_status == "shipped" and order.shipping is not None:
        order.shipping.shipped_at = datetime.now(UTC)
        order.shipping.carrier = carrier
        order.shipping.tracking_number = tracking_number
    elif to_status == "delivered" and order.shipping is not None:
        order.shipping.delivered_at = datetime.now(UTC)
    db.commit()


def release_reservation(db: Session, order: Order) -> None:
    """Give reserved stock back when a pending order is cancelled or its checkout expires."""
    product_ids = [item.product_id for item in order.items if item.product_id is not None]
    inventories = lock_inventory(db, product_ids)
    for item in order.items:
        if item.product_id is None:
            continue
        inventories[item.product_id].quantity_reserved -= item.quantity
        record_movement(
            db,
            product_id=item.product_id,
            order_id=order.id,
            reason="release",
            reserved_delta=-item.quantity,
            note="Reservation released",
        )


def mark_paid(db: Session, order: Order) -> None:
    """Turn the reservation into a real sale: remove the units from stock. Caller commits."""
    product_ids = [item.product_id for item in order.items if item.product_id is not None]
    inventories: dict[uuid.UUID, Inventory] = lock_inventory(db, product_ids)
    for item in order.items:
        if item.product_id is None:
            continue
        inventory = inventories[item.product_id]
        inventory.quantity_on_hand -= item.quantity
        inventory.quantity_reserved -= item.quantity
        record_movement(
            db,
            product_id=item.product_id,
            order_id=order.id,
            reason="sale",
            on_hand_delta=-item.quantity,
            reserved_delta=-item.quantity,
            note="Sold",
        )
    previous = order.status
    order.status = "paid"
    order.status_events.append(
        OrderStatusEvent(from_status=previous, to_status="paid", note="Payment confirmed")
    )
