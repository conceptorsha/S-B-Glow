import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.errors import ConflictError, NotFoundError
from app.models import Cart, CartItem, Inventory, Product, User
from app.schemas.cart import CartLineOut, CartOut
from app.services.inventory import available


def _load_cart(db: Session, user: User) -> Cart | None:
    return db.scalar(
        select(Cart)
        .where(Cart.user_id == user.id)
        .options(selectinload(Cart.items).selectinload(CartItem.product))
    )


def _get_or_create_cart(db: Session, user: User) -> Cart:
    cart = _load_cart(db, user)
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
        cart.items = []
    return cart


def _stock_available(db: Session, product_id: uuid.UUID) -> int:
    inventory = db.scalar(select(Inventory).where(Inventory.product_id == product_id))
    return available(inventory) if inventory else 0


def _check_stock(db: Session, product: Product, wanted: int) -> None:
    in_stock = _stock_available(db, product.id)
    if wanted > in_stock:
        raise ConflictError(f"Only {max(in_stock, 0)} unit(s) of '{product.name}' are available")


def get_cart(db: Session, user: User) -> CartOut:
    return to_cart_out(_load_cart(db, user))


def add_item(db: Session, user: User, product_id: uuid.UUID, quantity: int) -> CartOut:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise NotFoundError("Product not found")

    cart = _get_or_create_cart(db, user)
    existing = next((item for item in cart.items if item.product_id == product_id), None)
    new_quantity = quantity + (existing.quantity if existing else 0)
    _check_stock(db, product, new_quantity)

    if existing is None:
        db.add(CartItem(cart_id=cart.id, product_id=product_id, quantity=new_quantity))
    else:
        existing.quantity = new_quantity
    db.commit()
    return get_cart(db, user)


def update_item(db: Session, user: User, item_id: uuid.UUID, quantity: int) -> CartOut:
    item = _get_owned_item(db, user, item_id)
    _check_stock(db, item.product, quantity)
    item.quantity = quantity
    db.commit()
    return get_cart(db, user)


def remove_item(db: Session, user: User, item_id: uuid.UUID) -> CartOut:
    item = _get_owned_item(db, user, item_id)
    db.delete(item)
    db.commit()
    return get_cart(db, user)


def _get_owned_item(db: Session, user: User, item_id: uuid.UUID) -> CartItem:
    item = db.scalar(
        select(CartItem)
        .join(Cart, Cart.id == CartItem.cart_id)
        .where(CartItem.id == item_id, Cart.user_id == user.id)
        .options(selectinload(CartItem.product))
    )
    if item is None:
        raise NotFoundError("Cart item not found")
    return item


def to_cart_out(cart: Cart | None) -> CartOut:
    if cart is None:
        return CartOut(items=[], item_count=0, subtotal=Decimal("0.00"))
    lines = [line_for(item) for item in sorted(cart.items, key=lambda i: i.product.name)]
    return CartOut(
        items=lines,
        item_count=sum(line.quantity for line in lines),
        subtotal=sum((line.line_total for line in lines), Decimal("0.00")),
    )


def line_for(item: CartItem) -> CartLineOut:
    price = item.product.price
    return CartLineOut(
        id=item.id,
        product_id=item.product_id,
        product_name=item.product.name,
        unit_price=price,
        quantity=item.quantity,
        line_total=price * item.quantity,
        is_available=item.product.is_active,
    )
