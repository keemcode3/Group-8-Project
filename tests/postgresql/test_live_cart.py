"""Opt-in synthetic cart writes; scoped fixture cleanup. Never runs migrations."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from backend.retrobites.adapters.postgres_cart import PostgresCartConnection, PostgresCartRepository
from backend.retrobites.cart_app import create_cart_app, LocalCustomerAuthenticator
from backend.retrobites.errors import Conflict, ValidationFailed
from backend.retrobites.models import CartItem
from tests.backend.test_postgres_cart import request
from tools.integration.check import validate_value


@unittest.skipUnless(os.environ.get('RETROBITES_LIVE_CART_TEST') == '1',
                     'Live cart writes require RETROBITES_LIVE_CART_TEST=1')
class LiveCartTests(unittest.TestCase):
    def setUp(self):
        self.db = PostgresCartConnection()
        self.subject = 'cart-test-' + uuid.uuid4().hex
        self.guest = self.subject + '-guest'
        self.customer_token, self.guest_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.addCleanup(self.cleanup)
        with self.db.transaction() as connection:
            connection.execute('''INSERT INTO app_users (public_id, email, password_hash, full_name)
                                  VALUES (%s, %s, %s, %s)''',
                               (self.subject, self.subject + '@example.invalid', 'disabled-test-account', 'Synthetic cart test'))
            connection.execute('''INSERT INTO guest_sessions (public_id, token_hash, expires_at)
                                  VALUES (%s, %s, now() + interval '1 hour')''',
                               (self.guest, hashlib.sha256(self.guest_token.encode()).hexdigest()))
        self.auth = LocalCustomerAuthenticator(self.db, self.subject, self.customer_token)
        self.app = create_cart_app(authenticator=self.auth)
        self.spec = json.loads(Path('contracts/openapi.json').read_text(encoding='utf-8'))
        status, menu = request(self.app, '/api/menu')
        self.assertEqual(200, status, menu)
        self.item = next(i for i in menu['items'] if i['available'])
        self.headers = {'HTTP_AUTHORIZATION': 'Bearer ' + self.customer_token}

    def cleanup(self):
        with self.db.transaction() as connection:
            connection.execute('''DELETE FROM carts WHERE user_id IN (SELECT user_id FROM app_users WHERE public_id = %s)
                                  OR guest_session_id IN (SELECT guest_session_id FROM guest_sessions WHERE public_id = %s)''',
                               (self.subject, self.guest))
            connection.execute('DELETE FROM guest_sessions WHERE public_id = %s', (self.guest,))
            connection.execute('DELETE FROM app_users WHERE public_id = %s', (self.subject,))

    def create(self, headers=None):
        headers = self.headers if headers is None else headers
        status, body = request(self.app, '/api/carts', 'POST', **headers)
        self.assertEqual(201, status, body)
        self.assertEqual([], validate_value(self.spec, {'$ref': '#/components/schemas/CartCreated'}, body))
        return '/api/carts/' + body['cart']['id'], dict(headers, HTTP_X_CART_TOKEN=body['accessToken'])

    def add(self, path, headers):
        options = [o['id'] for o in self.item.get('customizations', []) if o['available']]
        payload = dict(menuItemId=self.item['id'], quantity=2, optionIds=options, specialInstructions='No salt')
        status, body = request(self.app, path + '/items', 'POST', payload, **headers)
        self.assertEqual(200, status, body)
        self.assertEqual([], validate_value(self.spec, {'$ref': '#/components/schemas/Cart'}, body))
        return body

    def test_customer_guest_crud_quote_and_restart(self):
        for headers in (self.headers, {'HTTP_X_GUEST_SESSION': self.guest_token}):
            with self.subTest(owner=list(headers)):
                path, credentials = self.create(headers)
                cart = self.add(path, credentials)
                self.assertEqual('No salt', cart['items'][0]['specialInstructions'])
                # Fresh Python process reads only from Neon; no shared Python state.
                script = ('import json,sys; from backend.retrobites.adapters.postgres_cart import '
                          'PostgresCartConnection,PostgresCartRepository; '
                          'print(json.dumps(PostgresCartRepository(PostgresCartConnection()).get_by_public_id(sys.argv[1]).to_dict()))')
                result = subprocess.run([sys.executable, '-c', script, cart['id']], capture_output=True, text=True, check=True)
                self.assertEqual(cart, json.loads(result.stdout))
                restarted = create_cart_app(authenticator=self.auth)
                self.assertEqual((200, cart), request(restarted, path, **credentials))
                status, quote = request(restarted, '/api/pricing/quote', 'POST',
                                        dict(cartId=cart['id'], cartRevision=cart['revision'], fulfillment={'type': 'pickup'}, totals={'total': 1}), **credentials)
                self.assertEqual(200, status, quote)
                self.assertEqual([], validate_value(self.spec, {'$ref': '#/components/schemas/Quote'}, quote))
                expected = 2 * (self.item['price']['amount'] + sum(o['priceAdjustment']['amount'] for o in self.item.get('customizations', []) if o['available']))
                self.assertEqual(expected, quote['totals']['subtotal']['amount'])
                item_path = path + '/items/' + cart['items'][0]['id']
                status, updated = request(self.app, item_path, 'PATCH', {'quantity': 3}, **credentials)
                self.assertEqual(200, status, updated)
                self.assertEqual(3, updated['items'][0]['quantity'])
                self.assertEqual(cart['items'][0]['optionIds'], updated['items'][0]['optionIds'])
                self.assertEqual('No salt', updated['items'][0]['specialInstructions'])
                status, removed = request(self.app, item_path, 'DELETE', **credentials)
                self.assertEqual(200, status, removed)
                self.assertEqual([], removed['items'])
                self.assertEqual(3, removed['revision'])

    def test_ownership_validation_and_failed_mutation_preserve_cart(self):
        path, credentials = self.create()
        cart = self.add(path, credentials)
        other = dict(HTTP_X_GUEST_SESSION=self.guest_token, HTTP_X_CART_TOKEN=credentials['HTTP_X_CART_TOKEN'])
        self.assertEqual(403, request(self.app, path, **other)[0])
        self.assertEqual(401, request(self.app, path, **self.headers)[0])
        self.assertEqual(403, request(self.app, path, **dict(self.headers, HTTP_X_CART_TOKEN='wrong'))[0])
        for payload in ({'menuItemId': self.item['id'], 'quantity': 0},
                        {'menuItemId': self.item['id'], 'quantity': 1, 'optionIds': ['nonexistent-test-option']},
                        {'menuItemId': self.item['id'], 'quantity': 1, 'specialInstructions': 'x'*501}):
            self.assertIn(request(self.app, path + '/items', 'POST', payload, **credentials)[0], (400, 422))
            self.assertEqual((200, cart), request(self.app, path, **credentials))
        repo = PostgresCartRepository(self.db)
        stored = repo.get_by_public_id(cart['id'])
        invalid = stored.with_items(stored.items + (CartItem(str(uuid.uuid4()), self.item['id'], 1, ('missing-test-option',)),))
        with self.assertRaises(ValidationFailed):
            repo.save_by_public_id(invalid, stored.revision)
        self.assertEqual(stored, repo.get_by_public_id(cart['id']))

    def test_concurrent_writes_one_wins_and_revoked_credential_fails(self):
        path, credentials = self.create()
        cart = self.add(path, credentials)
        repo = PostgresCartRepository(self.db)
        stored = repo.get_by_public_id(cart['id'])
        updated = stored.with_items(())
        def save():
            try:
                PostgresCartRepository(PostgresCartConnection()).save_by_public_id(updated, stored.revision)
                return 'saved'
            except Conflict:
                return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(['saved', 'conflict'], list(pool.map(lambda _: save(), range(2))))
        with self.db.transaction() as connection:
            connection.execute('UPDATE cart_access_credentials SET revoked_at = now() WHERE cart_id = (SELECT cart_id FROM carts WHERE public_id = %s)', (cart['id'],))
        self.assertEqual(404, request(self.app, path, **credentials)[0])

    def test_expired_guest_and_disabled_ordering(self):
        path, headers = self.create({'HTTP_X_GUEST_SESSION': self.guest_token})
        with self.db.transaction() as connection:
            connection.execute("UPDATE guest_sessions SET created_at = now() - interval '2 hours', expires_at = now() - interval '1 hour' WHERE public_id = %s", (self.guest,))
        self.assertEqual(401, request(self.app, path, **headers)[0])
        self.assertEqual(404, request(self.app, '/api/checkout', 'POST', **self.headers)[0])
