-- RetroBites initial schema; target PostgreSQL 19.x.
-- Run in the already-created `retrobites` database. This script is intended for
-- a fresh database and is not a migration or safe-to-rerun reset script.
-- No credentials or payment card data belong in this file.

BEGIN;

CREATE TABLE app_users (
    user_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL,
    password_hash text NOT NULL,
    full_name text NOT NULL CHECK (length(btrim(full_name)) > 0),
    phone text,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_users_email_nonempty CHECK (length(btrim(email)) > 0),
    CONSTRAINT app_users_password_hash_nonempty CHECK (length(btrim(password_hash)) > 0)
);
CREATE UNIQUE INDEX app_users_email_lower_uq ON app_users (lower(email));

CREATE TABLE app_roles (
    role_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    role_name text NOT NULL UNIQUE CHECK (role_name IN ('customer', 'staff', 'manager', 'admin')),
    description text
);

CREATE TABLE user_roles (
    user_id integer NOT NULL REFERENCES app_users(user_id) ON DELETE CASCADE,
    role_id integer NOT NULL REFERENCES app_roles(role_id) ON DELETE RESTRICT,
    assigned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, role_id)
);
CREATE INDEX user_roles_role_idx ON user_roles (role_id, user_id);

-- Only a one-way token digest is persisted. The raw capability token is returned
-- to the client once and must not be logged or stored in this database.
CREATE TABLE guest_sessions (
    guest_session_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    token_hash char(64) NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    contact_name text,
    contact_email text,
    contact_phone text,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CONSTRAINT guest_sessions_expiry_after_create CHECK (expires_at > created_at)
);

CREATE TABLE customer_addresses (
    address_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id integer NOT NULL REFERENCES app_users(user_id) ON DELETE CASCADE,
    label text,
    line1 text NOT NULL CHECK (length(btrim(line1)) > 0),
    line2 text,
    city text NOT NULL CHECK (length(btrim(city)) > 0),
    region text NOT NULL CHECK (length(btrim(region)) > 0),
    postal_code text NOT NULL CHECK (length(btrim(postal_code)) > 0),
    country char(2) NOT NULL DEFAULT 'US' CHECK (country = 'US'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX customer_addresses_user_idx ON customer_addresses (user_id, address_id);

CREATE TABLE menu_categories (
    category_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    name text NOT NULL UNIQUE CHECK (length(btrim(name)) > 0),
    description text,
    display_order integer NOT NULL DEFAULT 0,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX menu_categories_active_order_idx ON menu_categories (is_active, display_order, category_id);

CREATE TABLE menu_items (
    menu_item_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    category_id integer NOT NULL REFERENCES menu_categories(category_id) ON DELETE RESTRICT,
    name text NOT NULL CHECK (length(btrim(name)) > 0),
    description text,
    price_cents integer NOT NULL CHECK (price_cents >= 0),
    currency char(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    is_available boolean NOT NULL DEFAULT true,
    display_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX menu_items_category_available_idx ON menu_items (category_id, is_available, display_order, menu_item_id);

-- Options model the API's optionIds. Their prices are additions to the base
-- item price and are snapshotted on order_item_options at checkout.
CREATE TABLE menu_item_options (
    option_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    menu_item_id integer NOT NULL REFERENCES menu_items(menu_item_id) ON DELETE RESTRICT,
    name text NOT NULL CHECK (length(btrim(name)) > 0),
    price_delta_cents integer NOT NULL DEFAULT 0 CHECK (price_delta_cents >= 0),
    is_available boolean NOT NULL DEFAULT true,
    UNIQUE (menu_item_id, name),
    UNIQUE (menu_item_id, option_id)
);
CREATE INDEX menu_item_options_available_idx ON menu_item_options (menu_item_id, is_available, option_id);

CREATE TABLE carts (
    cart_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    user_id integer REFERENCES app_users(user_id) ON DELETE RESTRICT,
    guest_session_id integer REFERENCES guest_sessions(guest_session_id) ON DELETE RESTRICT,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'checked_out', 'abandoned', 'expired')),
    revision integer NOT NULL DEFAULT 0 CHECK (revision >= 0),
    expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT carts_exactly_one_owner CHECK ((user_id IS NOT NULL) <> (guest_session_id IS NOT NULL))
);
CREATE INDEX carts_user_status_idx ON carts (user_id, status, updated_at DESC) WHERE user_id IS NOT NULL;
CREATE INDEX carts_guest_status_idx ON carts (guest_session_id, status, updated_at DESC) WHERE guest_session_id IS NOT NULL;

CREATE TABLE cart_items (
    cart_item_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    cart_id integer NOT NULL REFERENCES carts(cart_id) ON DELETE CASCADE,
    menu_item_id integer NOT NULL REFERENCES menu_items(menu_item_id) ON DELETE RESTRICT,
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
    special_instructions text CHECK (special_instructions IS NULL OR length(special_instructions) <= 500),
    added_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (cart_id, cart_item_id),
    UNIQUE (cart_item_id, menu_item_id)
);
CREATE INDEX cart_items_cart_idx ON cart_items (cart_id, cart_item_id);

CREATE TABLE cart_item_options (
    cart_item_id integer NOT NULL REFERENCES cart_items(cart_item_id) ON DELETE CASCADE,
    menu_item_id integer NOT NULL,
    option_id integer NOT NULL,
    PRIMARY KEY (cart_item_id, option_id),
    FOREIGN KEY (cart_item_id, menu_item_id) REFERENCES cart_items(cart_item_id, menu_item_id) ON DELETE CASCADE,
    FOREIGN KEY (menu_item_id, option_id) REFERENCES menu_item_options(menu_item_id, option_id) ON DELETE RESTRICT
);
CREATE INDEX cart_item_options_option_idx ON cart_item_options (option_id, cart_item_id);

CREATE TABLE customer_orders (
    order_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    user_id integer REFERENCES app_users(user_id) ON DELETE SET NULL,
    guest_session_id integer REFERENCES guest_sessions(guest_session_id) ON DELETE SET NULL,
    cart_id integer UNIQUE REFERENCES carts(cart_id) ON DELETE SET NULL,
    source_address_id integer REFERENCES customer_addresses(address_id) ON DELETE SET NULL,
    idempotency_key text NOT NULL UNIQUE CHECK (length(btrim(idempotency_key)) > 0),
    request_fingerprint char(64) CHECK (request_fingerprint IS NULL OR request_fingerprint ~ '^[0-9a-f]{64}$'),
    order_status text NOT NULL DEFAULT 'pending' CHECK (order_status IN ('pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery', 'completed', 'cancelled')),
    fulfillment_type text NOT NULL CHECK (fulfillment_type IN ('pickup', 'delivery')),
    customer_name text NOT NULL CHECK (length(btrim(customer_name)) > 0),
    customer_email text NOT NULL CHECK (length(btrim(customer_email)) > 0),
    customer_phone text NOT NULL CHECK (length(btrim(customer_phone)) > 0),
    delivery_line1 text,
    delivery_line2 text,
    delivery_city text,
    delivery_region text,
    delivery_postal_code text,
    delivery_country char(2),
    subtotal_cents integer NOT NULL CHECK (subtotal_cents >= 0),
    discount_cents integer NOT NULL DEFAULT 0 CHECK (discount_cents >= 0),
    tax_cents integer NOT NULL DEFAULT 0 CHECK (tax_cents >= 0),
    delivery_fee_cents integer NOT NULL DEFAULT 0 CHECK (delivery_fee_cents >= 0),
    total_cents integer NOT NULL CHECK (total_cents >= 0),
    currency char(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    estimated_preparation_minutes integer CHECK (estimated_preparation_minutes IS NULL OR estimated_preparation_minutes >= 0),
    estimated_ready_at timestamptz,
    estimated_delivery_at timestamptz,
    requested_fulfillment_at timestamptz,
    placed_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT orders_have_owner CHECK (user_id IS NOT NULL OR guest_session_id IS NOT NULL),
    CONSTRAINT orders_discount_not_over_subtotal CHECK (discount_cents <= subtotal_cents),
    CONSTRAINT orders_total_arithmetic CHECK (total_cents = subtotal_cents - discount_cents + tax_cents + delivery_fee_cents),
    CONSTRAINT orders_fulfillment_fields CHECK (
        (fulfillment_type = 'pickup' AND delivery_line1 IS NULL AND delivery_line2 IS NULL AND delivery_city IS NULL AND delivery_region IS NULL AND delivery_postal_code IS NULL AND delivery_country IS NULL AND delivery_fee_cents = 0 AND estimated_delivery_at IS NULL)
        OR
        (fulfillment_type = 'delivery' AND delivery_line1 IS NOT NULL AND length(btrim(delivery_line1)) > 0 AND delivery_city IS NOT NULL AND length(btrim(delivery_city)) > 0 AND delivery_region IS NOT NULL AND length(btrim(delivery_region)) > 0 AND delivery_postal_code IS NOT NULL AND length(btrim(delivery_postal_code)) > 0 AND delivery_country = 'US')
    )
);
CREATE INDEX customer_orders_user_placed_idx ON customer_orders (user_id, placed_at DESC, order_id DESC) WHERE user_id IS NOT NULL;
CREATE INDEX customer_orders_guest_placed_idx ON customer_orders (guest_session_id, placed_at DESC, order_id DESC) WHERE guest_session_id IS NOT NULL;
CREATE INDEX customer_orders_status_placed_idx ON customer_orders (order_status, placed_at DESC);

CREATE TABLE order_items (
    order_item_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE CHECK (length(btrim(public_id)) > 0),
    order_id integer NOT NULL REFERENCES customer_orders(order_id) ON DELETE CASCADE,
    menu_item_id integer REFERENCES menu_items(menu_item_id) ON DELETE SET NULL,
    item_name_snapshot text NOT NULL CHECK (length(btrim(item_name_snapshot)) > 0),
    unit_price_cents integer NOT NULL CHECK (unit_price_cents >= 0),
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
    line_total_cents integer NOT NULL CHECK (line_total_cents >= 0),
    currency char(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    CONSTRAINT order_items_line_total CHECK (line_total_cents = unit_price_cents * quantity)
);
CREATE INDEX order_items_order_idx ON order_items (order_id, order_item_id);

CREATE TABLE order_item_options (
    order_item_option_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_item_id integer NOT NULL REFERENCES order_items(order_item_id) ON DELETE CASCADE,
    option_name_snapshot text NOT NULL CHECK (length(btrim(option_name_snapshot)) > 0),
    price_delta_cents integer NOT NULL CHECK (price_delta_cents >= 0)
);
CREATE INDEX order_item_options_item_idx ON order_item_options (order_item_id, order_item_option_id);

CREATE TABLE payments (
    payment_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id integer NOT NULL REFERENCES customer_orders(order_id) ON DELETE RESTRICT,
    provider text NOT NULL DEFAULT 'mock' CHECK (length(btrim(provider)) > 0),
    provider_reference text,
    payment_status text NOT NULL DEFAULT 'pending' CHECK (payment_status IN ('pending', 'paid', 'failed', 'refunded')),
    amount_cents integer NOT NULL CHECK (amount_cents >= 0),
    currency char(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT payments_provider_reference_nonempty CHECK (provider_reference IS NULL OR length(btrim(provider_reference)) > 0),
    UNIQUE (provider, provider_reference)
);
CREATE INDEX payments_order_created_idx ON payments (order_id, created_at DESC, payment_id DESC);
CREATE INDEX payments_status_created_idx ON payments (payment_status, created_at DESC);

CREATE TABLE order_status_history (
    history_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id integer NOT NULL REFERENCES customer_orders(order_id) ON DELETE CASCADE,
    from_status text CHECK (from_status IS NULL OR from_status IN ('pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery', 'completed', 'cancelled')),
    to_status text NOT NULL CHECK (to_status IN ('pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery', 'completed', 'cancelled')),
    changed_by_user_id integer REFERENCES app_users(user_id) ON DELETE SET NULL,
    note text,
    changed_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT order_status_history_change CHECK (from_status IS DISTINCT FROM to_status)
);
CREATE INDEX order_status_history_order_time_idx ON order_status_history (order_id, changed_at DESC, history_id DESC);

CREATE TABLE payment_events (
    payment_event_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payment_id integer NOT NULL REFERENCES payments(payment_id) ON DELETE RESTRICT,
    provider text NOT NULL CHECK (length(btrim(provider)) > 0),
    event_reference text NOT NULL CHECK (length(btrim(event_reference)) > 0),
    resulting_status text NOT NULL CHECK (resulting_status IN ('pending', 'paid', 'failed', 'refunded')),
    payload_fingerprint char(64) CHECK (payload_fingerprint IS NULL OR payload_fingerprint ~ '^[0-9a-f]{64}$'),
    received_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (provider, event_reference)
);
CREATE INDEX payment_events_payment_time_idx ON payment_events (payment_id, received_at DESC);

COMMIT;
