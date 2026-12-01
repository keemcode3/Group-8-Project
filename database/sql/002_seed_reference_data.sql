-- Deterministic development reference data. Do not run against production.
BEGIN;

INSERT INTO app_roles (role_name, description) VALUES
    ('customer', 'Registered customer'),
    ('staff', 'Restaurant staff member'),
    ('manager', 'Restaurant manager'),
    ('admin', 'System administrator')
ON CONFLICT (role_name) DO NOTHING;

INSERT INTO menu_categories (public_id, name, description, display_order) VALUES
    ('cat-burgers', 'Burgers', 'Diner burgers and sandwiches', 10),
    ('cat-sides', 'Sides', 'Classic diner sides', 20),
    ('cat-drinks', 'Drinks', 'Shakes, sodas, and coffee', 30)
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO menu_items (public_id, category_id, name, description, price_cents, display_order)
SELECT v.public_id, c.category_id, v.name, v.description, v.price_cents, v.display_order
FROM (VALUES
    ('item-classic-burger', 'Burgers', 'Classic Burger', 'Beef patty, lettuce, tomato, and diner sauce', 1099, 10),
    ('item-veggie-burger', 'Burgers', 'Veggie Burger', 'Seasoned vegetable patty with fresh toppings', 999, 20),
    ('item-fries', 'Sides', 'Diner Fries', 'Crisp seasoned fries', 399, 10),
    ('item-choc-shake', 'Drinks', 'Chocolate Shake', 'Thick chocolate milkshake', 549, 10),
    ('item-coffee', 'Drinks', 'House Coffee', 'Fresh brewed coffee', 249, 20)
) AS v(public_id, category_name, name, description, price_cents, display_order)
JOIN menu_categories c ON c.name = v.category_name
ON CONFLICT (public_id) DO NOTHING;

INSERT INTO menu_item_options (public_id, menu_item_id, name, price_delta_cents)
SELECT v.public_id, i.menu_item_id, v.name, v.price_delta_cents
FROM (VALUES
    ('opt-classic-extra-cheese', 'item-classic-burger', 'Extra cheese', 100),
    ('opt-classic-no-onion', 'item-classic-burger', 'No onion', 0),
    ('opt-veggie-extra-cheese', 'item-veggie-burger', 'Extra cheese', 100)
) AS v(public_id, item_public_id, name, price_delta_cents)
JOIN menu_items i ON i.public_id = v.item_public_id
ON CONFLICT (public_id) DO NOTHING;

COMMIT;
