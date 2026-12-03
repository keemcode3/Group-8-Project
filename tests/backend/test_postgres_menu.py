import io
import json
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from backend.retrobites.adapters.postgres import PostgresConnection, PostgresMenuRepository
from backend.retrobites.menu_app import create_menu_app


class FakeConnections:
    def __init__(self, rows):
        self.rows = rows

    @contextmanager
    def connect(self):
        yield self

    def execute(self, query, parameters):
        self.query, self.parameters = query, parameters
        return self

    def fetchall(self):
        return self.rows


def request(app, path):
    statuses = []
    body = b''.join(app({'REQUEST_METHOD': 'GET', 'PATH_INFO': path,
                         'wsgi.input': io.BytesIO()}, lambda status, headers: statuses.append(status)))
    return statuses[0], json.loads(body)


class PostgresMenuTests(unittest.TestCase):
    def test_mapping_and_parameterized_lookup(self):
        row = dict(public_id='item-test', name='Test', price_cents=1099, currency='USD',
                   is_available=False, category_public_id='cat-test', category_name='Test category',
                   option_public_id='opt-test', option_name='Cheese', price_delta_cents=100,
                   option_available=False)
        connections = FakeConnections([row])
        repo = PostgresMenuRepository(connections)
        item = repo.get("' OR true --")
        self.assertEqual(("' OR true --",), connections.parameters)
        self.assertNotIn("' OR true --", connections.query)
        self.assertFalse(item.available)
        self.assertEqual('cat-test', item.category_id)
        self.assertEqual(100, item.customizations[0].price_adjustment.amount)
        self.assertEqual(frozenset(), item.option_ids)
        connections.rows = []
        self.assertIsNone(repo.get('missing'))
        self.assertIsNone(repo.get_customizations('missing'))

    def test_missing_configuration_fails(self):
        with patch.dict('os.environ', {}, clear=True):
            with self.assertRaises(ValueError):
                PostgresConnection()

    def test_failure_is_sanitized_and_no_ordering_routes(self):
        app = create_menu_app('synthetic-secret')
        with patch.object(PostgresConnection, 'connect', side_effect=RuntimeError('synthetic-secret')):
            status, body = request(app, '/api/menu')
        self.assertTrue(status.startswith('500'))
        self.assertNotIn('synthetic-secret', json.dumps(body))
        self.assertTrue(request(app, '/api/carts')[0].startswith('404'))


if __name__ == '__main__':
    unittest.main()
