"""Class-project checkout and confirmation persistence using schema 001–005."""
from contextlib import contextmanager
import hmac
import uuid

from .postgres import PostgresMenuRepository
from .postgres_cart import PostgresCartRepository
from ..errors import Conflict
from ..models import (CheckoutClaim, Customization, Money, Order, OrderItemSnapshot,
                      OrderStatus, OwnerKind, OwnerRef, PaymentStatus, Totals)


class TransactionView:
    """Let existing repositories read on the checkout transaction's connection."""
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def transaction(self, **kwargs):
        yield self.connection


class MenuSnapshot:
    """One authoritative SQL read, shared by validation, pricing and snapshots."""
    def __init__(self, items):
        self.items = {item.id: item for item in items}

    def get(self, item_id):
        return self.items.get(item_id)

    def list(self):
        return list(self.items.values())

    def get_customizations(self, item_id):
        item = self.get(item_id)
        return item.option_ids if item else None


def timestamp(value):
    return value.isoformat().replace('+00:00', 'Z') if value is not None else None


class PostgresOrderRepository:
    """Only the MVP checkout/read/payment operations are exposed by the demo app."""
    def __init__(self, connections):
        self.connections = connections

    def begin_checkout(self, cart_public_id, expected_revision, idempotency_key,
                       request_fingerprint, owner, build_order):
        with self.connections.transaction() as connection:
            field, owner_id = PostgresCartRepository._owner(connection, owner)
            cart_row = connection.execute(f'''
                SELECT cart_id FROM carts WHERE public_id = %s AND {field} = %s FOR UPDATE
            ''', (cart_public_id, owner_id)).fetchone()
            if cart_row is None:
                raise Conflict('Cart is missing or belongs to another owner')
            replay = connection.execute(f'''
                SELECT public_id, request_fingerprint FROM customer_orders
                WHERE {field} = %s AND idempotency_key = %s
            ''', (owner_id, idempotency_key)).fetchone()
            if replay:
                if not hmac.compare_digest(replay['request_fingerprint'].strip(), request_fingerprint):
                    raise Conflict('Idempotency key was already used for a different checkout request')
                return CheckoutClaim(self._load(connection, replay['public_id']), False)
            view = TransactionView(connection)
            cart = PostgresCartRepository(view).get_by_public_id(cart_public_id)
            if (cart is None or cart.owner != owner or cart.checked_out
                    or isinstance(expected_revision, bool) or not isinstance(expected_revision, int)
                    or cart.revision != expected_revision):
                raise Conflict('Cart is missing, consumed or stale')
            menu = MenuSnapshot(PostgresMenuRepository(view).list())
            order = build_order(cart, menu)
            if order.owner != owner:
                raise Conflict('Order owner does not match cart')
            row = connection.execute(f'''
                INSERT INTO customer_orders
                    (public_id, {field}, cart_id, idempotency_key, request_fingerprint,
                     fulfillment_type, customer_name, customer_email, customer_phone,
                     delivery_line1, delivery_line2, delivery_city, delivery_region,
                     delivery_postal_code, delivery_country,
                     subtotal_cents, discount_cents, tax_cents, delivery_fee_cents, total_cents,
                     currency, estimated_ready_at, estimated_delivery_at, requested_fulfillment_at,
                     source_cart_public_id, source_cart_revision)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING order_id
            ''', self._order_values(order, owner_id, cart_row['cart_id'], idempotency_key,
                                    request_fingerprint, cart)).fetchone()
            order_id = row['order_id']
            connection.execute(f'''
                INSERT INTO order_access_credentials (public_id, order_id, {field}, credential_digest)
                VALUES (%s,%s,%s,%s)
            ''', (str(uuid.uuid4()), order_id, owner_id, order.access_token_hash))
            for item in order.items:
                source = connection.execute('SELECT menu_item_id FROM menu_items WHERE public_id = %s',
                                            (item.menu_item_id,)).fetchone()
                stored = connection.execute('''
                    INSERT INTO order_items (public_id, order_id, menu_item_id, item_name_snapshot,
                        unit_price_cents, quantity, line_total_cents, currency, special_instructions,
                        source_menu_item_public_id, snapshot_currency)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING order_item_id
                ''', (item.public_id, order_id, source['menu_item_id'], item.name, item.unit_price.amount,
                      item.quantity, item.unit_price.amount * item.quantity, item.unit_price.currency,
                      item.special_instructions, item.menu_item_id, item.unit_price.currency)).fetchone()
                for option in item.customizations:
                    connection.execute('''
                        INSERT INTO order_item_options (public_id, order_item_id, option_id,
                            option_name_snapshot, price_delta_cents, source_option_public_id)
                        VALUES (%s,%s,(SELECT option_id FROM menu_item_options WHERE public_id = %s),%s,%s,%s)
                    ''', (str(uuid.uuid4()), stored['order_item_id'], option.id, option.name,
                          option.price_adjustment.amount, option.id))
            connection.execute("INSERT INTO order_status_history (order_id, to_status) VALUES (%s, 'pending')", (order_id,))
            connection.execute("UPDATE carts SET status = 'checked_out', revision = revision + 1, updated_at = now() WHERE cart_id = %s", (cart_row['cart_id'],))
            return CheckoutClaim(order, True)

    @staticmethod
    def _order_values(order, owner_id, cart_id, key, fingerprint, cart):
        address = order.fulfillment.get('address', {}) if order.fulfillment['type'] == 'delivery' else {}
        delivery = order.fulfillment['type'] == 'delivery'
        return (order.id, owner_id, cart_id, key, fingerprint, order.fulfillment['type'],
                order.customer['name'], order.customer['email'], order.customer['phone'],
                *(address.get(k) for k in ('line1', 'line2', 'city', 'region', 'postalCode', 'country')),
                order.totals.subtotal.amount, order.totals.discount.amount, order.totals.tax.amount,
                order.totals.delivery_fee.amount, order.totals.total.amount, order.totals.total.currency,
                None if delivery else order.estimated_completion_at,
                order.estimated_completion_at if delivery else None,
                order.fulfillment.get('requestedTime'), cart.id, cart.revision)

    def get_by_public_id(self, order_public_id):
        with self.connections.transaction(readonly=True) as connection:
            return self._load(connection, order_public_id)

    def _load(self, connection, public_id):
        row = connection.execute('''
            SELECT o.*, u.public_id AS customer_subject, g.public_id AS guest_subject,
                   a.credential_digest, p.payment_status, p.provider_reference
            FROM customer_orders o
            LEFT JOIN app_users u ON u.user_id = o.user_id
            LEFT JOIN guest_sessions g ON g.guest_session_id = o.guest_session_id
            JOIN order_access_credentials a ON a.order_id = o.order_id
              AND a.user_id IS NOT DISTINCT FROM o.user_id
              AND a.guest_session_id IS NOT DISTINCT FROM o.guest_session_id
              AND a.revoked_at IS NULL AND (a.expires_at IS NULL OR a.expires_at > now())
            LEFT JOIN LATERAL (SELECT payment_status, provider_reference FROM payments
                              WHERE order_id = o.order_id ORDER BY payment_id DESC LIMIT 1) p ON true
            WHERE o.public_id = %s ORDER BY a.issued_at DESC LIMIT 1
        ''', (public_id,)).fetchone()
        if row is None:
            return None
        owner = (OwnerRef(OwnerKind.CUSTOMER, row['customer_subject']) if row['customer_subject']
                 else OwnerRef(OwnerKind.GUEST, row['guest_subject']))
        rows = connection.execute('''
            SELECT i.*, x.source_option_public_id, x.option_name_snapshot, x.price_delta_cents
            FROM order_items i LEFT JOIN order_item_options x ON x.order_item_id = i.order_item_id
            WHERE i.order_id = %s ORDER BY i.order_item_id, x.order_item_option_id
        ''', (row['order_id'],)).fetchall()
        grouped = {}
        for item in rows:
            entry = grouped.setdefault(item['order_item_id'], (item, []))
            if item['source_option_public_id'] is not None:
                entry[1].append(Customization(item['source_option_public_id'], item['option_name_snapshot'],
                                              Money(item['price_delta_cents'], item['snapshot_currency'].strip())))
        items = tuple(OrderItemSnapshot(i['source_menu_item_public_id'], i['item_name_snapshot'],
                      Money(i['unit_price_cents'], i['snapshot_currency'].strip()), i['quantity'],
                      tuple(o.id for o in options), i['special_instructions'], i['public_id'], tuple(options))
                      for i, options in grouped.values())
        currency = row['currency'].strip()
        totals = Totals(*(Money(row[k + '_cents'], currency) for k in ('subtotal', 'discount', 'tax', 'delivery_fee', 'total')))
        fulfillment = {'type': row['fulfillment_type']}
        if row['fulfillment_type'] == 'delivery':
            fulfillment['address'] = {key: row[col] for key, col in
                [('line1','delivery_line1'), ('city','delivery_city'), ('region','delivery_region'),
                 ('postalCode','delivery_postal_code'), ('country','delivery_country')]}
            if row['delivery_line2']:
                fulfillment['address']['line2'] = row['delivery_line2']
        if row['requested_fulfillment_at']:
            fulfillment['requestedTime'] = timestamp(row['requested_fulfillment_at'])
        return Order(row['public_id'], owner, row['credential_digest'].strip(), items, totals, fulfillment,
                     dict(name=row['customer_name'], email=row['customer_email'], phone=row['customer_phone']),
                     OrderStatus(row['order_status']), PaymentStatus(row['payment_status'] or 'pending'),
                     row['provider_reference'], timestamp(row['estimated_ready_at'] or row['estimated_delivery_at']),
                     timestamp(row['updated_at']), row['cancellation_reason'], row['order_version'])

    def record_payment(self, order_public_id, result, expected_version):
        if result.status != PaymentStatus.PAID or not result.reference.startswith('simulated_'):
            raise Conflict('This demo supports simulated successful payments only')
        with self.connections.transaction() as connection:
            row = connection.execute('SELECT order_id, order_version, order_status, total_cents, currency FROM customer_orders WHERE public_id = %s FOR UPDATE',
                                     (order_public_id,)).fetchone()
            if row is None or row['order_version'] != expected_version or row['order_status'] != 'pending':
                raise Conflict('Order changed before payment confirmation')
            connection.execute('''
                INSERT INTO payments (public_id, order_id, provider, provider_reference, payment_status,
                                      amount_cents, currency, attempt_key, attempt_status)
                VALUES (%s,%s,'simulated',%s,'paid',%s,%s,'initial','resolved')
            ''', (str(uuid.uuid4()), row['order_id'], result.reference, row['total_cents'], row['currency']))
            connection.execute("UPDATE customer_orders SET order_status = 'confirmed', order_version = order_version + 1, updated_at = now() WHERE order_id = %s", (row['order_id'],))
            connection.execute("INSERT INTO order_status_history (order_id, from_status, to_status, note) VALUES (%s, 'pending', 'confirmed', 'Simulated class-project payment; no charge')", (row['order_id'],))
            return self._load(connection, order_public_id)
