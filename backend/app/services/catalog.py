import uuid
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.errors import ConflictError, NotFoundError
from app.models import Category, Inventory, InventoryMovement, Product, ProductImage
from app.schemas.catalog import CategoryIn, CategoryUpdate, ImageIn, ProductIn, ProductUpdate
from app.services.inventory import lock_inventory, record_movement

SORT_OPTIONS = {
    "newest": (Product.created_at.desc(), Product.id),
    "price_asc": (Product.price.asc(), Product.id),
    "price_desc": (Product.price.desc(), Product.id),
    "name": (Product.name.asc(), Product.id),
}

# Columns that can be changed but never set to NULL.
REQUIRED_PRODUCT_FIELDS = {"name", "slug", "price", "category_id", "is_active"}


# --- Categories ----------------------------------------------------------------


def list_categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.name)))


def get_category(db: Session, category_id: uuid.UUID) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise NotFoundError("Category not found")
    return category


def create_category(db: Session, data: CategoryIn) -> Category:
    category = Category(name=data.name.strip(), slug=data.slug)
    db.add(category)
    _commit_or_conflict(db, "A category with this slug already exists")
    db.refresh(category)
    return category


def update_category(db: Session, category: Category, data: CategoryUpdate) -> Category:
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None and field in REQUIRED_PRODUCT_FIELDS | {"slug"}:
            continue
        setattr(category, field, value)
    _commit_or_conflict(db, "A category with this slug already exists")
    db.refresh(category)
    return category


def delete_category(db: Session, category: Category) -> None:
    has_products = db.scalar(select(Product.id).where(Product.category_id == category.id).limit(1))
    if has_products is not None:
        raise ConflictError("This category still has products. Move or delete them first.")
    db.delete(category)
    db.commit()


# --- Products ------------------------------------------------------------------


def _product_query():
    return select(Product).options(
        selectinload(Product.category),
        selectinload(Product.images),
        selectinload(Product.inventory),
    )


def get_product(db: Session, product_id: uuid.UUID, *, include_inactive: bool = False) -> Product:
    product = db.scalar(_product_query().where(Product.id == product_id))
    if product is None or (not product.is_active and not include_inactive):
        raise NotFoundError("Product not found")
    return product


def list_products(
    db: Session,
    *,
    q: str | None,
    category_slug: str | None,
    min_price: Decimal | None,
    max_price: Decimal | None,
    in_stock: bool | None,
    sort: str,
    limit: int,
    offset: int,
) -> tuple[list[Product], int]:
    """Public product search. Only active products are returned."""
    filters = [Product.is_active.is_(True)]
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        filters.append(
            or_(
                Product.name.ilike(pattern, escape="\\"),
                Product.description.ilike(pattern, escape="\\"),
            )
        )
    if category_slug:
        filters.append(Category.slug == category_slug)
    if min_price is not None:
        filters.append(Product.price >= min_price)
    if max_price is not None:
        filters.append(Product.price <= max_price)
    if in_stock:
        filters.append(Inventory.quantity_on_hand - Inventory.quantity_reserved > 0)

    def with_joins(stmt):
        # Joins are always added: they are inner joins, so they only drop products without a category or stock row.
        return stmt.join(Category, Category.id == Product.category_id).join(
            Inventory, Inventory.product_id == Product.id
        )

    total = db.scalar(with_joins(select(func.count(Product.id))).where(*filters))
    stmt = (
        with_joins(_product_query())
        .where(*filters)
        .order_by(*SORT_OPTIONS[sort])
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all()), total or 0


def create_product(db: Session, data: ProductIn) -> Product:
    _require_category(db, data.category_id)
    product = Product(
        category_id=data.category_id,
        name=data.name.strip(),
        slug=data.slug,
        description=data.description,
        price=data.price,
        is_active=data.is_active,
    )
    product.inventory = Inventory(quantity_on_hand=data.initial_stock, quantity_reserved=0)
    db.add(product)
    db.flush()
    if data.initial_stock > 0:
        record_movement(
            db,
            product_id=product.id,
            reason="restock",
            on_hand_delta=data.initial_stock,
            note="Initial stock",
        )
    _commit_or_conflict(db, "A product with this slug already exists")
    return get_product(db, product.id, include_inactive=True)


def update_product(db: Session, product: Product, data: ProductUpdate) -> Product:
    changes = data.model_dump(exclude_unset=True)
    if changes.get("category_id") is not None:
        _require_category(db, changes["category_id"])
    for field, value in changes.items():
        if value is None and field in REQUIRED_PRODUCT_FIELDS:
            continue
        if field == "name" and value is not None:
            value = value.strip()
        setattr(product, field, value)
    _commit_or_conflict(db, "A product with this slug already exists")
    return get_product(db, product.id, include_inactive=True)


def delete_product(db: Session, product: Product) -> None:
    inventory = db.scalar(select(Inventory).where(Inventory.product_id == product.id))
    if inventory is not None and inventory.quantity_reserved > 0:
        raise ConflictError(
            f"{inventory.quantity_reserved} unit(s) are reserved by pending orders. "
            "Deactivate the product instead of deleting it."
        )
    db.delete(product)
    db.commit()


# --- Images --------------------------------------------------------------------


def add_image(db: Session, product: Product, data: ImageIn) -> ProductImage:
    image = ProductImage(
        product_id=product.id,
        url=str(data.url),
        alt_text=data.alt_text,
        sort_order=data.sort_order,
    )
    db.add(image)
    _commit_or_conflict(db, "An image already uses this sort order for this product")
    db.refresh(image)
    return image


def delete_image(db: Session, product: Product, image_id: uuid.UUID) -> None:
    image = db.scalar(
        select(ProductImage).where(
            ProductImage.id == image_id, ProductImage.product_id == product.id
        )
    )
    if image is None:
        raise NotFoundError("Image not found")
    db.delete(image)
    db.commit()


# --- Inventory -----------------------------------------------------------------


def adjust_stock(db: Session, product: Product, change: int, note: str | None) -> Inventory:
    inventory = lock_inventory(db, [product.id]).get(product.id)
    if inventory is None:
        raise NotFoundError("This product has no inventory record")
    new_on_hand = inventory.quantity_on_hand + change
    if new_on_hand < inventory.quantity_reserved:
        raise ConflictError(
            f"Cannot reduce stock to {new_on_hand}: {inventory.quantity_reserved} unit(s) "
            "are reserved by pending orders"
        )
    inventory.quantity_on_hand = new_on_hand
    record_movement(
        db, product_id=product.id, reason="adjustment", on_hand_delta=change, note=note
    )
    db.commit()
    db.refresh(inventory)
    return inventory


def get_inventory(db: Session, product: Product) -> Inventory | None:
    return db.scalar(select(Inventory).where(Inventory.product_id == product.id))


def list_movements(
    db: Session, product: Product, limit: int, offset: int
) -> tuple[list[InventoryMovement], int]:
    base = select(InventoryMovement).where(InventoryMovement.product_id == product.id)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.scalars(
        base.order_by(InventoryMovement.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total or 0


# --- helpers -------------------------------------------------------------------


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _require_category(db: Session, category_id: uuid.UUID) -> None:
    if db.get(Category, category_id) is None:
        raise NotFoundError("Category not found")


def _commit_or_conflict(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(message) from exc
