import io
import json
import unittest
from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import patch

from backend.retrobites.adapters.postgres_cart import PostgresCartRepository
from backend.retrobites.cart_app import create_cart_app, LocalCustomerAuthenticator, PostgresGuestAuthenticator
from backend.retrobites.errors import Conflict, Unauthorized, ValidationFailed
from backend.retrobites.models import Cart, CartItem, OwnerKind, OwnerRef


def request(app, path, method='GET', body=None, **headers):
    statuses = []
    data = json.dumps(body).encode() if body is not None else b''
    env = dict(REQUEST_METHOD=method, PATH_INFO=path, CONTENT_LENGTH=str(len(data)),
               **{'wsgi.input': io.BytesIO(data)}, **headers)
    response = b''.join(app(env, lambda status, _: statuses.append(status)))
    return int(statuses[0].split()[0]), json.loads(response)


class ScriptedConnection:
    """Expect SQL results in order, recording whether the transaction aborted."""
    def __init__(self, results):
        self.results = iter(results)
        self.calls = []
        self.committed = self.aborted = False

    @contextmanager
    def transaction(self, **kwargs):
        try:
            yield self
            self.committed = True
        except Exception:
            self.aborted = True
            raise

    def execute(self, sql, args):
        self.calls.append((sql, args))
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        self.result = result
        return self

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result


class PostgresCartTests(unittest.TestCase):
    def setUp(self):
        self.owner = OwnerRef(OwnerKind.CUSTOMER, 'customer-test')
        self.cart = Cart('cart-test', 'a' * 64, self.owner)

    def test_create_customer_and_guest_with_digest(self):
        for kind in (OwnerKind.CUSTOMER, OwnerKind.GUEST):
            owner = OwnerRef(kind, "' OR true --")
            db = ScriptedConnection([{'id': 7}, {'cart_id': 8}, None])
            PostgresCartRepository(db).create(replace(self.cart, owner=owner), owner)
            self.assertTrue(db.committed)
            self.assertEqual((owner.subject,), db.calls[0][1])
            self.assertNotIn(owner.subject, db.calls[0][0])
            self.assertEqual('a' * 64, db.calls[-1][1][-1])

    def test_unknown_owner_and_mismatched_owner(self):
        db = ScriptedConnection([None])
        with self.assertRaises(Unauthorized):
            PostgresCartRepository(db).create(self.cart, self.owner)
        self.assertTrue(db.aborted)
        with self.assertRaises(Conflict):
            PostgresCartRepository(db).create(self.cart, OwnerRef(OwnerKind.GUEST, 'other'))

    def test_stale_revision_aborts_before_deletion(self):
        db = ScriptedConnection([{'id': 7}, {'cart_id': 8, 'revision': 4}])
        with self.assertRaises(Conflict):
            PostgresCartRepository(db).save_by_public_id(self.cart.with_items(()), 0)
        self.assertTrue(db.aborted)
        self.assertIn('FOR UPDATE', db.calls[-1][0])
        self.assertFalse(any('DELETE' in sql for sql, _ in db.calls))

    def test_revoked_credential_aborts(self):
        db = ScriptedConnection([{'id': 7}, {'cart_id': 8, 'revision': 0}, None])
        with self.assertRaises(Conflict):
            PostgresCartRepository(db).save_by_public_id(self.cart.with_items(()), 0)
        self.assertTrue(db.aborted)

    def test_option_failure_aborts_after_delete_and_insert(self):
        db = ScriptedConnection([{'id': 7}, {'cart_id': 8, 'revision': 0}, {'?column?': 1}, [], None,
                                 {'menu_item_id': 9, 'is_available': True, 'is_active': True},
                                 {'cart_item_id': 10}, None])
        cart = self.cart.with_items((CartItem('line', 'burger', 2, ('wrong-option',), 'No salt'),))
        with self.assertRaises(ValidationFailed):
            PostgresCartRepository(db).save_by_public_id(cart, 0)
        self.assertTrue(db.aborted)
        self.assertFalse(db.committed)
        self.assertTrue(any('DELETE' in sql for sql, _ in db.calls))

    def test_unavailable_new_item_aborts(self):
        db = ScriptedConnection([{'id': 7}, {'cart_id': 8, 'revision': 0}, {'x': 1}, [], None,
                                 {'menu_item_id': 9, 'is_available': False, 'is_active': True}])
        with self.assertRaises(ValidationFailed):
            PostgresCartRepository(db).save_by_public_id(self.cart.with_items((CartItem('line', 'burger', 1),)), 0)
        self.assertTrue(db.aborted)

    def test_successful_write_preserves_instructions_options_and_revision(self):
        db = ScriptedConnection([{'id': 7}, {'cart_id': 8, 'revision': 0}, {'x': 1}, [], None,
                                 {'menu_item_id': 9, 'is_available': True, 'is_active': True},
                                 {'cart_item_id': 10}, {'option_id': 11, 'is_available': True}, None, None])
        cart = self.cart.with_items((CartItem('line', 'burger', 2, ('cheese',), 'No salt'),))
        PostgresCartRepository(db).save_by_public_id(cart, 0)
        self.assertTrue(db.committed)
        self.assertIn(('line', 8, 9, 2, 'No salt'), [args for _, args in db.calls])
        self.assertIn((10, 9, 11), [args for _, args in db.calls])
        self.assertEqual((1, 8), db.calls[-1][1])

    def test_read_maps_owner_items_options_and_consumed_state(self):
        row = dict(cart_id=1, public_id='cart-test', revision=3, status='checked_out',
                   customer_subject=None, guest_subject='guest-test', credential_digest='a'*64)
        item = dict(cart_item_id=2, public_id='line', menu_public_id='burger', quantity=2,
                    special_instructions='No salt', option_public_id='cheese')
        db = ScriptedConnection([row, [item]])
        cart = PostgresCartRepository(db).get_by_public_id('cart-test')
        self.assertEqual(OwnerRef(OwnerKind.GUEST, 'guest-test'), cart.owner)
        self.assertTrue(cart.checked_out)
        self.assertEqual((CartItem('line', 'burger', 2, ('cheese',), 'No salt'),), cart.items)

    def test_missing_cart(self):
        self.assertIsNone(PostgresCartRepository(ScriptedConnection([None])).get_by_public_id('missing'))

    def test_guest_auth_uses_digest_and_expiry(self):
        db = ScriptedConnection([{'public_id': 'guest-test'}])
        auth = PostgresGuestAuthenticator(db)
        self.assertIsNone(auth.authenticate({}).owner)
        self.assertEqual('guest-test', auth.authenticate({'HTTP_X_GUEST_SESSION': 'opaque'}).owner.subject)
        self.assertNotIn('opaque', str(db.calls))
        self.assertIn('expires_at > now()', db.calls[0][0])

    def test_customer_local_auth_is_explicit_and_validates_db(self):
        with self.assertRaises(ValueError):
            LocalCustomerAuthenticator(None, 'customer-test', 'short')
        db = ScriptedConnection([{'public_id': 'customer-test'}])
        auth = LocalCustomerAuthenticator(db, 'customer-test', 't'*32)
        self.assertIsNone(auth.authenticate({'HTTP_AUTHORIZATION': 'Bearer wrong'}).owner)
        self.assertEqual(self.owner, auth.authenticate({'HTTP_AUTHORIZATION': 'Bearer ' + 't'*32}).owner)

    def test_cart_composition_has_no_checkout_payment_or_mock_fallback(self):
        app = create_cart_app('synthetic-secret')
        self.assertEqual(401, request(app, '/api/carts', 'POST')[0])
        for path in ('/api/checkout', '/api/orders/anything/payment/retry'):
            self.assertEqual(404, request(app, path, 'POST')[0])
        with patch('backend.retrobites.adapters.postgres_cart.PostgresCartConnection.transaction', side_effect=RuntimeError('synthetic-secret')):
            status, body = request(app, '/api/carts', 'POST', HTTP_X_GUEST_SESSION='token')
            self.assertEqual(500, status)
            self.assertNotIn('synthetic-secret', json.dumps(body))
