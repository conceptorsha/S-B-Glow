from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Address, User
from app.schemas.orders import AddressIn


def list_addresses(db: Session, user: User) -> list[Address]:
    return list(
        db.scalars(
            select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id)
        )
    )


def create_address(db: Session, user: User, data: AddressIn) -> Address:
    if data.is_default:
        # Keep the one-default-per-user rule: clear the old default first.
        db.execute(
            update(Address).where(Address.user_id == user.id, Address.is_default.is_(True)).values(is_default=False)
        )
    address = Address(user_id=user.id, **data.model_dump())
    db.add(address)
    db.commit()
    db.refresh(address)
    return address
