-- Read-only verification queries. Run after 001, 002, and 003.
-- Each query should return the stated result. Constraint probes are wrapped in
-- savepoints so an expected failure does not abort the session.

SELECT current_database() AS database_name, version() AS server_version;
SELECT count(*) AS table_count
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE';

SELECT tc.table_name, tc.constraint_name, tc.constraint_type
FROM information_schema.table_constraints tc
WHERE tc.table_schema = 'public' AND tc.constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY', 'UNIQUE', 'CHECK')
ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name;

SELECT COUNT(*) AS menu_items, COUNT(DISTINCT public_id) AS distinct_public_ids FROM menu_items;
SELECT COUNT(*) AS carts, COUNT(DISTINCT public_id) AS distinct_cart_public_ids FROM carts;
SELECT COUNT(*) AS orders, COUNT(DISTINCT idempotency_key) AS distinct_idempotency_keys FROM customer_orders;
SELECT c.public_id, ((c.user_id IS NOT NULL)::integer + (c.guest_session_id IS NOT NULL)::integer) AS owner_count
FROM carts c;
SELECT COUNT(*) AS cart_credentials FROM cart_access_credentials;
SELECT COUNT(*) AS order_credentials FROM order_access_credentials;
SELECT COUNT(*) AS orders_with_nonnegative_versions
FROM customer_orders WHERE order_version >= 0;
SELECT COUNT(*) AS orders_with_source_cart_revision
FROM customer_orders WHERE source_cart_public_id IS NOT NULL AND source_cart_revision IS NOT NULL;
SELECT COUNT(*) AS payment_attempt_keys FROM payments WHERE length(attempt_key) > 0;
SELECT order_status, count(*) FROM customer_orders GROUP BY order_status ORDER BY order_status;
SELECT indexname FROM pg_indexes WHERE schemaname = 'public'
  AND indexname IN ('customer_orders_user_idempotency_uq', 'customer_orders_guest_idempotency_uq');

-- Public-ID uniqueness and duplicate idempotency are enforced by unique indexes.
SELECT indexname FROM pg_indexes WHERE schemaname = 'public'
  AND (indexname LIKE '%public_id%' OR indexname LIKE '%idempotency%' OR indexname LIKE '%email%')
ORDER BY indexname;

-- Expected failure probes. Each DO block catches the expected constraint error
-- so the verification script can continue in pgAdmin without an aborted session.
DO $$
BEGIN
    INSERT INTO customer_orders (
        public_id, guest_session_id, idempotency_key, order_status, fulfillment_type,
        customer_name, customer_email, customer_phone,
        subtotal_cents, discount_cents, tax_cents, delivery_fee_cents, total_cents
    )
    SELECT 'probe-duplicate-order', guest_session_id, 'demo-checkout-1001', 'pending', 'pickup',
           'Probe', 'probe@example.test', '212-555-0199', 0, 0, 0, 0, 0
    FROM guest_sessions LIMIT 1;
    RAISE EXCEPTION 'duplicate idempotency key was accepted';
EXCEPTION WHEN unique_violation THEN
    RAISE NOTICE 'PASS duplicate idempotency key rejected';
END $$;

DO $$
BEGIN
    INSERT INTO carts (public_id, user_id, guest_session_id, status)
    SELECT 'probe-two-owners', user_id, guest_session_id, 'active'
    FROM app_users CROSS JOIN guest_sessions LIMIT 1;
    RAISE EXCEPTION 'cart with two owners was accepted';
EXCEPTION WHEN check_violation THEN
    RAISE NOTICE 'PASS cart with two owners rejected';
END $$;

DO $$
BEGIN
    INSERT INTO carts (public_id, status) VALUES ('probe-no-owner', 'active');
    RAISE EXCEPTION 'cart without owner was accepted';
EXCEPTION WHEN check_violation THEN
    RAISE NOTICE 'PASS cart without owner rejected';
END $$;

-- Transaction rollback probe: this row must not exist after the transaction.
BEGIN;
INSERT INTO menu_categories (public_id, name) VALUES ('probe-rollback', 'Probe Rollback');
ROLLBACK;
SELECT COUNT(*) AS rollback_rows FROM menu_categories WHERE public_id = 'probe-rollback';
