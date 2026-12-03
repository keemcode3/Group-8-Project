-- Neon deployment compatibility migration.
-- Apply once after 004_backend_integration_remediation.sql.
-- Uses standard PostgreSQL features supported by Neon; no extensions or secrets.
BEGIN;

-- Align persisted states with the backend pickup and delivery state machines.
ALTER TABLE customer_orders DROP CONSTRAINT IF EXISTS customer_orders_order_status_check;
ALTER TABLE customer_orders ADD CONSTRAINT customer_orders_order_status_check CHECK
    (order_status IN ('pending', 'confirmed', 'accepted', 'preparing',
      'ready_for_pickup', 'picked_up', 'out_for_delivery', 'delivered',
      'completed', 'cancelled'));
ALTER TABLE order_status_history DROP CONSTRAINT IF EXISTS order_status_history_from_status_check;
ALTER TABLE order_status_history DROP CONSTRAINT IF EXISTS order_status_history_to_status_check;
ALTER TABLE order_status_history ADD CONSTRAINT order_status_history_from_status_check CHECK
    (from_status IS NULL OR from_status IN ('pending', 'confirmed', 'accepted', 'preparing',
      'ready_for_pickup', 'picked_up', 'out_for_delivery', 'delivered',
      'completed', 'cancelled'));
ALTER TABLE order_status_history ADD CONSTRAINT order_status_history_to_status_check CHECK
    (to_status IN ('pending', 'confirmed', 'accepted', 'preparing', 'ready_for_pickup',
      'picked_up', 'out_for_delivery', 'delivered', 'completed', 'cancelled'));

-- Preserve the source cart identity and exact revision used by checkout.
ALTER TABLE customer_orders ADD COLUMN source_cart_public_id text;
UPDATE customer_orders o
SET source_cart_public_id = c.public_id
FROM carts c WHERE c.cart_id = o.cart_id AND o.source_cart_public_id IS NULL;
ALTER TABLE customer_orders ADD COLUMN source_cart_revision integer;
UPDATE customer_orders o SET source_cart_revision = CASE WHEN c.status = 'checked_out' THEN GREATEST(c.revision - 1, 0) ELSE c.revision END
FROM carts c WHERE c.cart_id = o.cart_id AND o.source_cart_revision IS NULL;
ALTER TABLE customer_orders ADD CONSTRAINT customer_orders_source_revision_check
    CHECK (source_cart_revision IS NULL OR source_cart_revision >= 0);
CREATE INDEX customer_orders_source_cart_idx
    ON customer_orders (source_cart_public_id, source_cart_revision);

-- Existing rows are backfilled from their owner. New checkout rows must include
-- a canonical request fingerprint for safe owner-scoped replay.
UPDATE customer_orders SET request_fingerprint = repeat('0', 64)
WHERE request_fingerprint IS NULL;
ALTER TABLE customer_orders ALTER COLUMN request_fingerprint SET NOT NULL;
ALTER TABLE customer_orders ADD CONSTRAINT customer_orders_fingerprint_format
    CHECK (request_fingerprint ~ '^[0-9a-f]{64}$');

-- Keep source public IDs and complete customization snapshots after catalog rows
-- are deactivated or removed from future menu reads.
ALTER TABLE order_items ADD COLUMN source_menu_item_public_id text;
UPDATE order_items oi SET source_menu_item_public_id = mi.public_id
FROM menu_items mi WHERE mi.menu_item_id = oi.menu_item_id
  AND oi.source_menu_item_public_id IS NULL;
ALTER TABLE order_items ALTER COLUMN source_menu_item_public_id SET NOT NULL;
ALTER TABLE order_items ADD COLUMN snapshot_currency char(3) NOT NULL DEFAULT 'USD';
ALTER TABLE order_items ADD CONSTRAINT order_items_snapshot_currency_check CHECK (snapshot_currency = 'USD');
ALTER TABLE order_item_options ADD COLUMN source_option_public_id text;
UPDATE order_item_options oio SET source_option_public_id = mio.public_id
FROM menu_item_options mio WHERE mio.option_id = oio.option_id
  AND oio.source_option_public_id IS NULL;
ALTER TABLE order_item_options ALTER COLUMN source_option_public_id SET NOT NULL;

-- Durable payment attempts are unique per order and attempt key. Provider
-- references remain non-sensitive identifiers; no card fields are introduced.
ALTER TABLE payments ADD COLUMN attempt_key text;
ALTER TABLE payments ADD COLUMN attempt_status text NOT NULL DEFAULT 'reserved'
    CHECK (attempt_status IN ('reserved', 'resolved', 'abandoned'));
UPDATE payments SET attempt_key = COALESCE(provider_reference, 'legacy-' || payment_id::text)
WHERE attempt_key IS NULL;
ALTER TABLE payments ALTER COLUMN attempt_key SET NOT NULL;
ALTER TABLE payments ADD CONSTRAINT payments_attempt_key_nonempty CHECK (length(btrim(attempt_key)) > 0);
CREATE UNIQUE INDEX payments_order_attempt_key_uq ON payments (order_id, attempt_key);
ALTER TABLE payments ADD CONSTRAINT payments_result_reference_check
    CHECK (payment_status = 'pending' OR provider_reference IS NOT NULL);
ALTER TABLE payment_events ADD COLUMN event_fingerprint char(64);
ALTER TABLE payment_events ADD CONSTRAINT payment_events_fingerprint_format
    CHECK (event_fingerprint IS NULL OR event_fingerprint ~ '^[0-9a-f]{64}$');

-- Preserve cancellation reason and trusted audit actor separately from free-form
-- history notes. Existing notes remain intact.
ALTER TABLE customer_orders ADD COLUMN cancellation_reason text;
ALTER TABLE order_status_history ADD COLUMN audit_actor_public_id text;

COMMIT;
