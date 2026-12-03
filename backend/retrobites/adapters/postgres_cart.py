"""Persistent cart adapter for schema 001 + 004. No schema/bootstrap writes."""
from contextlib import contextmanager
import uuid

from .postgres import PostgresConnection
from ..errors import Conflict, Unauthorized, ValidationFailed
from ..models import Cart, CartItem, OwnerKind, OwnerRef


class PostgresCartConnection(PostgresConnection):
    @contextmanager
    def transaction(self, *, readonly=False):
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(self._database_url, connect_timeout=10, row_factory=dict_row) as connection:
            if readonly:
                connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            connection.execute("SET LOCAL statement_timeout = '10s'")
            connection.execute("SET LOCAL lock_timeout = '10s'")
            try:
                yield connection
            except Exception as error:
                if getattr(error, 'sqlstate', None) in {'23505', '40001', '40P01', '55P03'}:
                    raise Conflict('Cart write conflicts with another request; retry after reading the cart') from error
                raise


class PostgresCartRepository:
    def __init__(self, connections):
        self.connections = connections

    @staticmethod
    def _owner(connection, owner):
        if owner.kind == OwnerKind.CUSTOMER:
            row = connection.execute('SELECT user_id AS id FROM app_users WHERE public_id = %s AND is_active',
                                     (owner.subject,)).fetchone()
            field = 'user_id'
        elif owner.kind == OwnerKind.GUEST:
            row = connection.execute('SELECT guest_session_id AS id FROM guest_sessions WHERE public_id = %s AND expires_at > now()',
                                     (owner.subject,)).fetchone()
            field = 'guest_session_id'
        else:
            row = None
        if row is None:
            raise Unauthorized('Customer or guest session is inactive or missing')
        return field, row['id']

    def create(self, cart, owner):
        if cart.owner != owner:
            raise Conflict('Cart owner does not match trusted owner context')
        with self.connections.transaction() as connection:
            field, owner_id = self._owner(connection, owner)
            # field is selected only from the two fixed identifiers above.
            row = connection.execute(
                f'INSERT INTO carts (public_id, {field}, revision) VALUES (%s, %s, %s) RETURNING cart_id',
                (cart.id, owner_id, cart.revision)).fetchone()
            connection.execute(
                f'INSERT INTO cart_access_credentials (public_id, cart_id, {field}, credential_digest) VALUES (%s, %s, %s, %s)',
                (str(uuid.uuid4()), row['cart_id'], owner_id, cart.access_token_hash))

    def get_by_public_id(self, cart_public_id):
        with self.connections.transaction(readonly=True) as connection:
            row = connection.execute('''
                SELECT c.cart_id, c.public_id, c.revision, c.status,
                       u.public_id AS customer_subject, g.public_id AS guest_subject,
                       a.credential_digest
                FROM carts c
                LEFT JOIN app_users u ON u.user_id = c.user_id
                LEFT JOIN guest_sessions g ON g.guest_session_id = c.guest_session_id
                JOIN cart_access_credentials a ON a.cart_id = c.cart_id
                  AND a.user_id IS NOT DISTINCT FROM c.user_id
                  AND a.guest_session_id IS NOT DISTINCT FROM c.guest_session_id
                WHERE c.public_id = %s AND a.revoked_at IS NULL
                  AND (a.expires_at IS NULL OR a.expires_at > now())
                  AND (c.expires_at IS NULL OR c.expires_at > now())
                  AND (u.is_active OR g.expires_at > now())
                ORDER BY a.issued_at DESC, a.cart_access_credential_id DESC LIMIT 1
            ''', (cart_public_id,)).fetchone()
            if row is None:
                return None
            owner = OwnerRef(OwnerKind.CUSTOMER, row['customer_subject']) if row['customer_subject'] else OwnerRef(OwnerKind.GUEST, row['guest_subject'])
            items = connection.execute('''
                SELECT ci.cart_item_id, ci.public_id, m.public_id AS menu_public_id,
                       ci.quantity, ci.special_instructions, o.public_id AS option_public_id
                FROM cart_items ci JOIN menu_items m ON m.menu_item_id = ci.menu_item_id
                LEFT JOIN cart_item_options cio ON cio.cart_item_id = ci.cart_item_id
                LEFT JOIN menu_item_options o ON o.option_id = cio.option_id
                WHERE ci.cart_id = %s ORDER BY ci.cart_item_id, o.public_id
            ''', (row['cart_id'],)).fetchall()
            grouped = {}
            for item in items:
                entry = grouped.setdefault(item['cart_item_id'], (item, []))
                if item['option_public_id'] is not None:
                    entry[1].append(item['option_public_id'])
            return Cart(row['public_id'], row['credential_digest'].strip(), owner,
                        tuple(CartItem(i['public_id'], i['menu_public_id'], i['quantity'], tuple(options), i['special_instructions'])
                              for i, options in grouped.values()), row['revision'], row['status'] != 'active')

    def save_by_public_id(self, cart, expected_revision):
        with self.connections.transaction() as connection:
            field, owner_id = self._owner(connection, cart.owner)
            row = connection.execute(f'''
                SELECT cart_id, revision FROM carts
                WHERE public_id = %s AND {field} = %s AND status = 'active'
                  AND (expires_at IS NULL OR expires_at > now()) FOR UPDATE
            ''', (cart.id, owner_id)).fetchone()
            if row is None or row['revision'] != expected_revision or cart.revision != expected_revision + 1:
                raise Conflict('Cart was modified by another request')
            credential = connection.execute(f'''
                SELECT 1 FROM cart_access_credentials WHERE cart_id = %s AND {field} = %s
                  AND credential_digest = %s AND revoked_at IS NULL
                  AND (expires_at IS NULL OR expires_at > now()) FOR SHARE
            ''', (row['cart_id'], owner_id, cart.access_token_hash)).fetchone()
            if credential is None:
                raise Conflict('Cart credential is no longer active')
            existing = {r['public_id'] for r in connection.execute(
                'SELECT public_id FROM cart_items WHERE cart_id = %s', (row['cart_id'],)).fetchall()}
            # Replace the aggregate within the locked transaction. Any invalid item,
            # constraint failure, or timeout rolls back deletions and revision too.
            connection.execute('DELETE FROM cart_items WHERE cart_id = %s', (row['cart_id'],))
            for item in cart.items:
                menu = connection.execute('''
                    SELECT m.menu_item_id, m.is_available, c.is_active FROM menu_items m
                    JOIN menu_categories c ON c.category_id = m.category_id
                    WHERE m.public_id = %s FOR SHARE OF m, c
                ''', (item.menu_item_id,)).fetchone()
                if menu is None:
                    raise ValidationFailed('Menu item does not exist')
                if item.id not in existing and not (menu['is_available'] and menu['is_active']):
                    raise ValidationFailed('Menu item is unavailable')
                stored = connection.execute('''
                    INSERT INTO cart_items (public_id, cart_id, menu_item_id, quantity, special_instructions)
                    VALUES (%s, %s, %s, %s, %s) RETURNING cart_item_id
                ''', (item.id, row['cart_id'], menu['menu_item_id'], item.quantity, item.special_instructions)).fetchone()
                for option_id in item.option_ids:
                    option = connection.execute('SELECT option_id, is_available FROM menu_item_options WHERE public_id = %s AND menu_item_id = %s FOR SHARE',
                                                (option_id, menu['menu_item_id'])).fetchone()
                    if option is None or (item.id not in existing and not option['is_available']):
                        raise ValidationFailed('One or more customizations are invalid')
                    connection.execute('INSERT INTO cart_item_options (cart_item_id, menu_item_id, option_id) VALUES (%s, %s, %s)',
                                       (stored['cart_item_id'], menu['menu_item_id'], option['option_id']))
            connection.execute('UPDATE carts SET revision = %s, updated_at = now() WHERE cart_id = %s',
                               (cart.revision, row['cart_id']))
