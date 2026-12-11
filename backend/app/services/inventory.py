"""Stock bookkeeping. Every change to quantity_on_hand or quantity_reserved is paired with a movement row."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Inventory, InventoryMovement


def available(inventory: Inventory) -> int:
    return inventory.quantity_on_hand - inventory.quantity_reserved


def lock_inventory(db: Session, product_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Inventory]:
    """Lock the stock rows for these products until the transaction ends.

    Rows are locked in product_id order so two concurrent orders cannot deadlock.
    """
    ids = sorted(set(product_ids))
    if not ids:
        return {}
    rows = db.scalars(
        select(Inventory)
        .where(Inventory.product_id.in_(ids))
        .order_by(Inventory.product_id)
        .with_for_update()
    ).all()
    return {row.product_id: row for row in rows}


def record_movement(
    db: Session,
    *,
    product_id: uuid.UUID | None,
    reason: str,
    on_hand_delta: int = 0,
    reserved_delta: int = 0,
    order_id: uuid.UUID | None = None,
    note: str | None = None,
) -> None:
    db.add(
        InventoryMovement(
            product_id=product_id,
            order_id=order_id,
            on_hand_delta=on_hand_delta,
            reserved_delta=reserved_delta,
            reason=reason,
            note=note,
        )
    )
