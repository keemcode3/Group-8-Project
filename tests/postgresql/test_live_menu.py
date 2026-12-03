"""Explicit opt-in, read-only Neon verification. Never runs migrations or writes."""
import json
import os
from pathlib import Path
import unittest

from backend.retrobites.menu_app import create_menu_app
from tests.backend.test_postgres_menu import request
from tools.integration.check import validate_value


@unittest.skipUnless(os.environ.get('RETROBITES_LIVE_MENU_TEST') == '1', 'Live read-only test requires explicit opt-in')
class LiveMenuTests(unittest.TestCase):
    def test_live_menu_and_availability(self):
        app = create_menu_app()
        status, body = request(app, '/api/menu')
        self.assertTrue(status.startswith('200'), body)
        spec = json.loads(Path('contracts/openapi.json').read_text())
        self.assertEqual([], validate_value(spec, {'$ref': '#/components/schemas/Menu'}, body))
        self.assertEqual({'Veggie Burger', 'Classic Burger', 'Diner Fries', 'House Coffee', 'Chocolate Shake'},
                         {item['name'] for item in body['items']})
        self.assertEqual(5, len(body['items']))
        for item in body['items']:
            self.assertIn('category', item)
            status, availability = request(app, '/api/menu/items/' + item['id'] + '/availability')
            self.assertTrue(status.startswith('200'))
            self.assertEqual({'itemId': item['id'], 'available': item['available']}, availability)
        self.assertTrue(request(app, '/api/menu/items/nonexistent-live-test/availability')[0].startswith('404'))
        Path('live-menu-response.json').write_text(json.dumps(body, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main()
