-- Phase 3 remediation migration for the reviewed backend integration.
-- Apply after 001, 002, and 003 in the same database. PostgreSQL 19.x.
-- This migration does not guess the missing approved order transition matrix.
BEGIN;

-- Public identity mapping for registered users and guest sessions.
ALTER TABLE app_users ADD COLUMN public_id text;
UPDATE app_users SET public_id = 'user-' || user_id::text WHERE public_id IS NULL;
ALTER TABLE app_users ALTER COLUMN public_id SET NOT NULL;
ALTER TABLE app_users ADD CONSTRAINT app_users_public_id_uq UNIQUE (public_id);

ALTER TABLE guest_sessions ADD COLUMN public_id text;
UPDATE guest_sessions SET public_id = 'guest-' || guest_session_id::text WHERE public_id IS NULL;
ALTER TABLE guest_sessions ALTER COLUMN public_id SET NOT NULL;
ALTER TABLE guest_sessions ADD CONSTRAINT guest_sessions_public_id_uq UNIQUE (public_id);

-- Credential digests are separate from resource rows so rotation/revocation and
-- ownership can be enforced without storing raw capability tokens.
CREATE TABLE cart_access_credentials (
    cart_access_credential_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE,
    cart_id integer NOT NULL REFERENCES carts(cart_id) ON DELETE CASCADE,
    user_id integer REFERENCES app_users(user_id) ON DELETE CASCADE,
    guest_session_id integer REFERENCES guest_sessions(guest_session_id) ON DELETE CASCADE,
    credential_digest char(64) NOT NULL UNIQUE CHECK (credential_digest ~ '^[0-9a-f]{64}$'),
    issued_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz,
    revoked_at timestamptz,
    CONSTRAINT cart_access_one_owner CHECK ((user_id IS NOT NULL) <> (guest_session_id IS NOT NULL)),
    CONSTRAINT cart_access_expiry CHECK (expires_at IS NULL OR expires_at > issued_at)
);
CREATE INDEX cart_access_cart_active_idx ON cart_access_credentials (cart_id, revoked_at, expires_at);

CREATE TABLE order_access_credentials (
    order_access_credential_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id text NOT NULL UNIQUE,
    order_id integer NOT NULL REFERENCES customer_orders(order_id) ON DELETE CASCADE,
    user_id integer REFERENCES app_users(user_id) ON DELETE CASCADE,
    guest_session_id integer REFERENCES guest_sessions(guest_session_id) ON DELETE CASCADE,
    credential_digest char(64) NOT NULL UNIQUE CHECK (credential_digest ~ '^[0-9a-f]{64}$'),
    issued_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz,
    revoked_at timestamptz,
    CONSTRAINT order_access_one_owner CHECK ((user_id IS NOT NULL) <> (guest_session_id IS NOT NULL)),
    CONSTRAINT order_access_expiry CHECK (expires_at IS NULL OR expires_at > issued_at)
);
CREATE INDEX order_access_order_active_idx ON order_access_credentials (order_id, revoked_at, expires_at);

-- Durable optimistic concurrency version for staff/status/order updates.
ALTER TABLE customer_orders ADD COLUMN order_version integer NOT NULL DEFAULT 0;
ALTER TABLE customer_orders ADD CONSTRAINT customer_orders_version_nonnegative CHECK (order_version >= 0);

-- Idempotency is unique within the owning registered user or guest session,
-- rather than globally. Existing rows are backfilled from their owner.
ALTER TABLE customer_orders DROP CONSTRAINT customer_orders_idempotency_key_key;
ALTER TABLE customer_orders ADD CONSTRAINT customer_orders_idempotency_owner_check
    CHECK ((user_id IS NOT NULL) <> (guest_session_id IS NOT NULL));
CREATE UNIQUE INDEX customer_orders_user_idempotency_uq
    ON customer_orders (user_id, idempotency_key) WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX customer_orders_guest_idempotency_uq
    ON customer_orders (guest_session_id, idempotency_key) WHERE guest_session_id IS NOT NULL;

-- Preserve complete item/customization snapshots and public identifiers.
ALTER TABLE order_item_options ADD COLUMN public_id text;
UPDATE order_item_options SET public_id = 'order-option-' || order_item_option_id::text WHERE public_id IS NULL;
ALTER TABLE order_item_options ALTER COLUMN public_id SET NOT NULL;
ALTER TABLE order_item_options ADD CONSTRAINT order_item_options_public_id_uq UNIQUE (public_id);
ALTER TABLE order_item_options ADD COLUMN option_id integer REFERENCES menu_item_options(option_id) ON DELETE SET NULL;
ALTER TABLE order_items ADD COLUMN special_instructions text;
ALTER TABLE order_items ADD CONSTRAINT order_items_special_instructions_length
    CHECK (special_instructions IS NULL OR length(special_instructions) <= 500);

-- Durable payment-attempt identity and provider result metadata.
ALTER TABLE payments ADD COLUMN public_id text;
UPDATE payments SET public_id = 'payment-' || payment_id::text WHERE public_id IS NULL;
ALTER TABLE payments ALTER COLUMN public_id SET NOT NULL;
ALTER TABLE payments ADD CONSTRAINT payments_public_id_uq UNIQUE (public_id);
ALTER TABLE payments ADD COLUMN result_code text;
ALTER TABLE payments ADD COLUMN result_message text;
ALTER TABLE payment_events ADD COLUMN public_id text;
UPDATE payment_events SET public_id = 'payment-event-' || payment_event_id::text WHERE public_id IS NULL;
ALTER TABLE payment_events ALTER COLUMN public_id SET NOT NULL;
ALTER TABLE payment_events ADD CONSTRAINT payment_events_public_id_uq UNIQUE (public_id);
ALTER TABLE payment_events ADD COLUMN provider_result text;

COMMIT;
