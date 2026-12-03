-- Database-only cart verification for an isolated Neon development branch.
-- Uses rollback probes and leaves no fixture changes committed.
SELECT current_database(), current_schema(), version();
SELECT public_id, user_id, guest_session_id,
       ((user_id IS NOT NULL)::integer + (guest_session_id IS NOT NULL)::integer) AS owner_count
FROM carts ORDER BY public_id;
SELECT count(*) AS invalid_cart_owner_rows FROM carts
WHERE ((user_id IS NOT NULL)::integer + (guest_session_id IS NOT NULL)::integer) <> 1;
SELECT mi.public_id AS menu_item_id, mio.public_id AS option_id,
       mio.name, mio.price_delta_cents, mio.is_available
FROM menu_items mi JOIN menu_item_options mio ON mio.menu_item_id = mi.menu_item_id
ORDER BY mi.public_id, mio.public_id;
SELECT ci.public_id AS cart_item_id, mi.public_id AS menu_item_id,
       mio.public_id AS option_id, mio.price_delta_cents, ci.special_instructions
FROM cart_items ci JOIN menu_items mi ON mi.menu_item_id = ci.menu_item_id
LEFT JOIN cart_item_options cio ON cio.cart_item_id = ci.cart_item_id
LEFT JOIN menu_item_options mio ON mio.option_id = cio.option_id
ORDER BY ci.public_id, mio.public_id;
BEGIN;
SELECT cart_id, revision FROM carts WHERE public_id = 'cart-guest-demo' FOR UPDATE;
UPDATE carts SET revision = revision + 1, updated_at = now()
WHERE public_id = 'cart-guest-demo' AND revision =
      (SELECT revision FROM carts WHERE public_id = 'cart-guest-demo');
SELECT public_id, revision FROM carts WHERE public_id = 'cart-guest-demo';
ROLLBACK;
SELECT public_id, revision FROM carts WHERE public_id = 'cart-guest-demo';
DO $$
BEGIN
  INSERT INTO cart_items (public_id, cart_id, menu_item_id, quantity, special_instructions)
  SELECT 'probe-special-instructions', cart_id, menu_item_id, 1, repeat('x', 501)
  FROM cart_items LIMIT 1;
  RAISE EXCEPTION 'special-instructions limit was not enforced';
EXCEPTION WHEN check_violation THEN
  RAISE NOTICE 'PASS special-instructions limit';
END $$;
-- Concurrent test: Session A runs BEGIN; SELECT cart_id FROM carts WHERE
-- public_id='cart-guest-demo' FOR UPDATE;. Session B runs SET lock_timeout='2s';
-- then an expected-revision UPDATE. B must block/time out while A holds the lock.
