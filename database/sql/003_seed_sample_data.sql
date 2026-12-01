-- Synthetic development accounts, guest session, carts, and one order.
-- Password hashes are inert fixtures; no plaintext password is stored.
BEGIN;

INSERT INTO app_users (email, password_hash, full_name, phone)
VALUES ('alex.demo@example.test', '$argon2id$v=19$m=65536,t=3,p=1$synthetic$fixture-hash', 'Alex Demo', '212-555-0101')
ON CONFLICT DO NOTHING;

INSERT INTO user_roles (user_id, role_id)
SELECT u.user_id, r.role_id FROM app_users u CROSS JOIN app_roles r
WHERE u.email = 'alex.demo@example.test' AND r.role_name = 'customer'
ON CONFLICT DO NOTHING;

INSERT INTO guest_sessions (token_hash, contact_name, contact_email, contact_phone, expires_at)
VALUES ('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'Jamie Guest', 'jamie.guest@example.test', '212-555-0102', now() + interval '7 days')
ON CONFLICT (token_hash) DO NOTHING;

INSERT INTO customer_addresses (user_id, label, line1, city, region, postal_code, country)
SELECT user_id, 'Home', '123 Example Avenue', 'New York', 'NY', '10001', 'US'
FROM app_users WHERE email = 'alex.demo@example.test'
  AND NOT EXISTS (SELECT 1 FROM customer_addresses a WHERE a.user_id = app_users.user_id AND a.label = 'Home');

INSERT INTO carts (public_id, user_id, status, revision)
SELECT 'cart-registered-demo', user_id, 'active', 0 FROM app_users
WHERE email = 'alex.demo@example.test'
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO carts (public_id, guest_session_id, status, revision)
SELECT 'cart-guest-demo', guest_session_id, 'active', 0 FROM guest_sessions
WHERE token_hash = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO cart_items (public_id, cart_id, menu_item_id, quantity, special_instructions)
SELECT 'cart-item-registered-burger', c.cart_id, i.menu_item_id, 2, 'Cut in half'
FROM carts c JOIN menu_items i ON i.public_id = 'item-classic-burger'
WHERE c.public_id = 'cart-registered-demo'
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO cart_items (public_id, cart_id, menu_item_id, quantity)
SELECT 'cart-item-guest-fries', c.cart_id, i.menu_item_id, 1
FROM carts c JOIN menu_items i ON i.public_id = 'item-fries'
WHERE c.public_id = 'cart-guest-demo'
ON CONFLICT (public_id) DO NOTHING;

-- A completed synthetic pickup order with immutable item pricing snapshots.
INSERT INTO customer_orders (
    public_id, user_id, cart_id, idempotency_key, request_fingerprint,
    order_status, fulfillment_type, customer_name, customer_email, customer_phone,
    subtotal_cents, discount_cents, tax_cents, delivery_fee_cents, total_cents,
    estimated_preparation_minutes, estimated_ready_at
)
SELECT 'order-demo-1001', u.user_id, c.cart_id, 'demo-checkout-1001', repeat('b', 64),
       'completed', 'pickup', u.full_name, u.email, u.phone,
       2198, 0, 0, 0, 2198, 20, now() + interval '20 minutes'
FROM app_users u JOIN carts c ON c.public_id = 'cart-registered-demo'
WHERE u.email = 'alex.demo@example.test'
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO order_items (public_id, order_id, menu_item_id, item_name_snapshot, unit_price_cents, quantity, line_total_cents)
SELECT 'order-item-demo-1001-1', o.order_id, i.menu_item_id, 'Classic Burger', 1099, 2, 2198
FROM customer_orders o JOIN menu_items i ON i.public_id = 'item-classic-burger'
WHERE o.public_id = 'order-demo-1001'
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO order_status_history (order_id, from_status, to_status, note)
SELECT order_id, NULL, 'pending', 'Synthetic fixture order created'
FROM customer_orders WHERE public_id = 'order-demo-1001'
  AND NOT EXISTS (SELECT 1 FROM order_status_history h WHERE h.order_id = customer_orders.order_id);
INSERT INTO order_status_history (order_id, from_status, to_status, note)
SELECT order_id, 'pending', 'confirmed', 'Synthetic fixture payment accepted'
FROM customer_orders WHERE public_id = 'order-demo-1001'
  AND NOT EXISTS (SELECT 1 FROM order_status_history h WHERE h.order_id = customer_orders.order_id AND h.to_status = 'confirmed');
INSERT INTO order_status_history (order_id, from_status, to_status, note)
SELECT order_id, 'confirmed', 'preparing', 'Synthetic fixture preparation started'
FROM customer_orders WHERE public_id = 'order-demo-1001'
  AND NOT EXISTS (SELECT 1 FROM order_status_history h WHERE h.order_id = customer_orders.order_id AND h.to_status = 'preparing');
INSERT INTO order_status_history (order_id, from_status, to_status, note)
SELECT order_id, 'preparing', 'ready_for_pickup', 'Synthetic fixture ready for pickup'
FROM customer_orders WHERE public_id = 'order-demo-1001'
  AND NOT EXISTS (SELECT 1 FROM order_status_history h WHERE h.order_id = customer_orders.order_id AND h.to_status = 'ready_for_pickup');
INSERT INTO order_status_history (order_id, from_status, to_status, note)
SELECT order_id, 'ready_for_pickup', 'completed', 'Synthetic fixture completed'
FROM customer_orders WHERE public_id = 'order-demo-1001'
  AND NOT EXISTS (SELECT 1 FROM order_status_history h WHERE h.order_id = customer_orders.order_id AND h.to_status = 'completed');

INSERT INTO payments (order_id, provider, provider_reference, payment_status, amount_cents)
SELECT order_id, 'mock', 'mock-payment-demo-1001', 'paid', 2198
FROM customer_orders WHERE public_id = 'order-demo-1001'
ON CONFLICT (provider, provider_reference) DO NOTHING;

UPDATE carts SET status = 'checked_out', revision = 1, updated_at = now()
WHERE public_id = 'cart-registered-demo';

COMMIT;
