# Database design

Written for: developers working on the backend. Source of truth for the schema is `backend/app/models.py`; the migration is `backend/alembic/versions/3f1a9c2b7d10_initial_schema.py`.

## ER diagram

```mermaid
erDiagram
    USERS ||--o| CUSTOMER_PROFILES : has
    USERS ||--o{ ADDRESSES : "address book"
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDERS : places
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : "added as"
    CATEGORIES ||--o{ PRODUCTS : groups
    PRODUCTS ||--o{ PRODUCT_IMAGES : shows
    PRODUCTS ||--o| INVENTORY : "stock for"
    PRODUCTS ||--o{ ORDER_ITEMS : "referenced by"
    ORDERS ||--|{ ORDER_ITEMS : contains
    ORDERS ||--o{ PAYMENTS : "paid by"
    ORDERS ||--o| SHIPPING_INFORMATION : "shipped via"
    ORDERS ||--o{ ORDER_STATUS_EVENTS : "history of"
    ORDERS ||--o{ INVENTORY_MOVEMENTS : "stock change for"
    PRODUCTS ||--o{ INVENTORY_MOVEMENTS : "stock history of"

    USERS {
        uuid id PK
        string email UK
        string password_hash
        bool is_active
        bool is_admin
        timestamptz created_at
        timestamptz updated_at
    }

    CUSTOMER_PROFILES {
        uuid id PK
        uuid user_id FK,UK
        string first_name
        string last_name
        string phone "nullable"
        timestamptz created_at
        timestamptz updated_at
    }

    ADDRESSES {
        uuid id PK
        uuid user_id FK
        string label "nullable"
        string recipient_name
        string line1
        string line2 "nullable"
        string city
        string state_region "nullable"
        string postal_code
        char_2 country_code
        string phone "nullable"
        bool is_default "one per user, partial unique"
        timestamptz created_at
        timestamptz updated_at
    }

    CATEGORIES {
        uuid id PK
        string name
        string slug UK
        timestamptz created_at
        timestamptz updated_at
    }

    PRODUCTS {
        uuid id PK
        uuid category_id FK
        string name
        string slug UK
        text description "nullable"
        numeric_10_2 price
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }

    PRODUCT_IMAGES {
        uuid id PK
        uuid product_id FK
        string url
        string alt_text "nullable"
        int sort_order "unique per product"
        timestamptz created_at
        timestamptz updated_at
    }

    INVENTORY {
        uuid id PK
        uuid product_id FK,UK
        int quantity_on_hand
        int quantity_reserved
        timestamptz created_at
        timestamptz updated_at
    }

    CARTS {
        uuid id PK
        uuid user_id FK,UK
        timestamptz created_at
        timestamptz updated_at
    }

    CART_ITEMS {
        uuid id PK
        uuid cart_id FK
        uuid product_id FK
        int quantity
        timestamptz created_at
        timestamptz updated_at
    }

    ORDERS {
        uuid id PK
        uuid user_id FK
        string status
        numeric_10_2 subtotal
        numeric_10_2 shipping_fee
        numeric_10_2 total
        timestamptz created_at
        timestamptz updated_at
    }

    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        uuid product_id FK "nullable"
        string product_name
        numeric_10_2 unit_price
        int quantity
    }

    PAYMENTS {
        uuid id PK
        uuid order_id FK
        string provider
        string provider_payment_id UK "nullable"
        numeric_10_2 amount
        char_3 currency
        string status
        timestamptz created_at
        timestamptz updated_at
    }

    SHIPPING_INFORMATION {
        uuid id PK
        uuid order_id FK,UK
        string recipient_name
        string line1
        string line2 "nullable"
        string city
        string state_region "nullable"
        string postal_code
        char_2 country_code
        string phone "nullable"
        string shipping_method
        string carrier "nullable"
        string tracking_number "nullable"
        timestamptz shipped_at "nullable"
        timestamptz delivered_at "nullable"
        timestamptz created_at
        timestamptz updated_at
    }

    INVENTORY_MOVEMENTS {
        uuid id PK
        uuid product_id FK "nullable"
        uuid order_id FK "nullable"
        int on_hand_delta
        int reserved_delta
        string reason
        string note "nullable"
        timestamptz created_at
    }

    ORDER_STATUS_EVENTS {
        uuid id PK
        uuid order_id FK
        string from_status "nullable"
        string to_status
        string note "nullable"
        timestamptz created_at
    }

    REVOKED_TOKENS {
        string jti PK
        timestamptz expires_at
        timestamptz revoked_at
    }
```

## Tables

| Table | Purpose | Key rules |
|---|---|---|
| `users` | Login accounts. | `email` is unique. Passwords are stored only as hashes. |
| `customer_profiles` | Personal details, 1:1 with `users`. | `user_id` is unique. Deleting the user deletes the profile. |
| `addresses` | A user's saved address book. | At most one `is_default` per user (partial unique index). |
| `categories` | Flat product groups (no nesting yet). | `slug` is unique and used in URLs. |
| `products` | Catalogue items. | `price` cannot be negative. A category with products cannot be deleted (`RESTRICT`). |
| `product_images` | Ordered images for a product. | `sort_order` is unique per product. Deleting the product deletes its images. |
| `inventory` | Stock per product, 1:1 with `products`. | `quantity_reserved` cannot exceed `quantity_on_hand`, and neither can be negative. |
| `carts` | One cart per user. | `user_id` is unique. Guest carts are not supported. |
| `cart_items` | Products in a cart. | One row per product per cart (unique). `quantity > 0`. |
| `orders` | One purchase by one user. | `status` is one of `pending`, `paid`, `shipped`, `delivered`, `cancelled`. `total = subtotal + shipping_fee` is enforced. |
| `order_items` | Lines within an order. | `product_name` and `unit_price` are copied at purchase time. `product_id` becomes `NULL` if the product is deleted. |
| `payments` | Payment attempts and results for an order. | `provider_payment_id` is unique when present. `status` is one of `pending`, `succeeded`, `failed`, `refunded`. |
| `shipping_information` | Shipment for an order, 1:1. | The address is copied in, so edits to the address book do not change past shipments. Holds carrier, tracking, and ship/deliver times. |
| `inventory_movements` | Append-only log of every stock change. | `reason` is one of `restock`, `adjustment`, `reservation`, `release`, `sale`. Each row must change stock (deltas not both zero). History survives product or order deletion (`SET NULL`). |
| `order_status_events` | One row per order status change, for order history. | Deleted with its order (`CASCADE`). |
| `revoked_tokens` | Access tokens logged out before they expired. | `jti` is the primary key. Rows can be deleted once `expires_at` has passed. |

## Decisions

| Decision | Reason |
|---|---|
| UUID primary keys, generated in Python | Ids are not guessable from URLs, and they can be created before a row is flushed. |
| Money as `NUMERIC(10, 2)` | Exact decimal arithmetic. Floats cause rounding errors in totals. |
| Snapshot fields on `order_items` and `shipping_information` | An order must show what the customer actually paid and where it was sent, even after the catalogue or address book changes. |
| Stock in `inventory`, not on `products` | One place for stock levels, and room for reservations and multiple warehouses later. |
| Customer details split from `users` | Login data and personal data have different access and retention needs. |
| `created_at` / `updated_at` on most tables | Needed for auditing and admin screens. `order_items` is append-only, so it has no timestamps. |
| Constraint and index names follow one convention (`backend/app/db.py`) | Migrations and models stay in agreement, so Alembic autogenerate reports no drift. |

## Not covered yet

- Product variants (size, colour), reviews, coupons, and tax. These are not in the Phase 2 list.
- Payment provider integration. `payments` only records the outcome.

## Inspecting the database and running SQL

Written for: developers who need to look at data or run queries by hand.

**Option 1: Supabase dashboard (no setup).** Open the project, then:
- *Table Editor* lists every table, shows rows, and lets you filter and edit them.
- *SQL Editor* runs any SQL. Example: `select * from products;`

**Option 2: `psql` from a terminal.** Use the connection string in `backend/.env` (`DATABASE_URL`), changing the driver prefix from `postgresql+psycopg://` to `postgresql://`. Put the password in the `PGPASSWORD` environment variable rather than typing it on the command line. Supabase requires SSL, so also set `PGSSLMODE=require`.

```bash
psql "postgresql://USER@HOST:5432/DBNAME"
\dt              -- list tables
\d products      -- columns, constraints, and indexes for one table
\di              -- list indexes
select version_num from alembic_version;   -- current migration
\q               -- quit
```

**Option 3: from Python, using the app's own engine.**

```bash
cd backend
.venv\Scripts\python.exe -c "from sqlalchemy import text; from app.db import engine; \
with engine.connect() as c: print(c.execute(text('select count(*) from users')).scalar())"
```

**Checking that the schema matches the models:** from `backend/`, run `alembic check`. It prints "No new upgrade operations detected" when the database is up to date.

## Changing the schema

1. Edit `backend/app/models.py`.
2. From `backend/`, run `alembic revision --autogenerate -m "describe the change"`.
3. Read the generated file, then run `alembic upgrade head`.
