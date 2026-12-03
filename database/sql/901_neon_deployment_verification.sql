-- Read-only Neon deployment verification. Run after 001 through 005 and seeds.
-- This script makes no writes and is safe on the shared development branch.
SELECT current_database() AS database_name, current_schema() AS schema_name, version() AS server_version;
SELECT count(*) AS table_count FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE';
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'public' AND table_name IN (
 'app_users','app_roles','user_roles','guest_sessions','customer_addresses',
 'menu_categories','menu_items','menu_item_options','carts','cart_items',
 'cart_item_options','customer_orders','order_items','order_item_options',
 'payments','order_status_history','payment_events',
 'cart_access_credentials','order_access_credentials') ORDER BY table_name;
SELECT conrelid::regclass AS table_name, conname AS constraint_name, contype
FROM pg_constraint WHERE connamespace = 'public'::regnamespace
ORDER BY conrelid::regclass::text, conname;
SELECT indexrelid::regclass AS index_name, indrelid::regclass AS table_name
FROM pg_index WHERE indrelid::regclass::text NOT LIKE 'pg_%'
ORDER BY indrelid::regclass::text, indexrelid::regclass::text;
SELECT c.name AS category, i.public_id, i.name, i.price_cents, i.currency,
       i.is_available, o.public_id AS option_public_id, o.name AS option_name,
       o.price_delta_cents, o.is_available AS option_available
FROM menu_categories c JOIN menu_items i ON i.category_id = c.category_id
LEFT JOIN menu_item_options o ON o.menu_item_id = i.menu_item_id
ORDER BY c.display_order, i.display_order, i.public_id, o.public_id;
SELECT public_id, user_id, guest_session_id, status, revision FROM carts ORDER BY public_id;
SELECT public_id, order_status, order_version, source_cart_public_id,
       source_cart_revision, subtotal_cents, total_cents
FROM customer_orders ORDER BY public_id;
SELECT p.public_id, p.order_id, p.attempt_key, p.provider, p.provider_reference,
       p.payment_status, p.attempt_status FROM payments p ORDER BY p.order_id, p.payment_id;
SELECT o.public_id, h.from_status, h.to_status, h.changed_at
FROM customer_orders o JOIN order_status_history h ON h.order_id = o.order_id
ORDER BY o.public_id, h.changed_at, h.history_id;
SELECT table_name, column_name FROM information_schema.columns
WHERE table_schema = 'public' AND (
 (table_name = 'customer_orders' AND column_name IN ('source_cart_public_id','source_cart_revision','order_version','request_fingerprint','cancellation_reason'))
 OR (table_name = 'payments' AND column_name IN ('attempt_key','attempt_status'))
 OR (table_name = 'order_items' AND column_name IN ('source_menu_item_public_id','snapshot_currency'))
 OR (table_name = 'order_item_options' AND column_name IN ('source_option_public_id')))
ORDER BY table_name, column_name;
