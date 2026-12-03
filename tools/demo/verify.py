"""Manual-only HTTP + Neon MVP check. Leaves one synthetic demo order for review."""
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.retrobites.demo_app import DEMO_GUEST_TOKEN
from backend.retrobites.adapters.postgres_cart import PostgresCartConnection
from tools.integration.check import validate_value


def verify():
    if os.environ.get('RETROBITES_DEMO_E2E') != '1':
        raise SystemExit('Set RETROBITES_DEMO_E2E=1 to create a synthetic demo order in Neon.')
    base = os.environ.get('RETROBITES_API_URL', 'http://127.0.0.1:8000').rstrip('/')
    headers = {'X-Guest-Session': os.environ.get('RETROBITES_DEMO_GUEST_TOKEN', DEMO_GUEST_TOKEN)}
    spec = json.loads((ROOT / 'contracts/openapi.json').read_text(encoding='utf-8'))

    def call(method, path, body=None, *, expected=200, schema=None, override=None):
        payload = json.dumps(body).encode() if body is not None else None
        actual_headers = dict(headers if override is None else override)
        if payload is not None:
            actual_headers['Content-Type'] = 'application/json'
        request = Request(base + path, data=payload, headers=actual_headers, method=method)
        try:
            response = urlopen(request, timeout=60)
        except HTTPError as error:
            response = error
        with response:
            result = json.load(response)
            if response.code != expected:
                raise AssertionError(f'{method} {path}: expected {expected}, got {response.code}; {result}')
        if schema:
            errors = validate_value(spec, {'$ref': '#/components/schemas/' + schema}, result)
            if errors:
                raise AssertionError(errors)
        return result

    menu = call('GET', '/api/menu', schema='Menu')
    available = [item for item in menu['items'] if item['available']]
    if not available:
        raise AssertionError('Demo needs an available menu item in Neon')
    item = next((item for item in available if any(o['available'] for o in item.get('customizations', []))), available[0])
    options = [o for o in item.get('customizations', []) if o['available']]
    availability = call('GET', '/api/menu/items/' + item['id'] + '/availability')
    assert availability == {'itemId': item['id'], 'available': True}
    created = call('POST', '/api/carts', expected=201, schema='CartCreated')
    headers['X-Cart-Token'] = created['accessToken']
    path = '/api/carts/' + created['cart']['id']
    payload = dict(menuItemId=item['id'], quantity=1, optionIds=[o['id'] for o in options], specialInstructions='Synthetic demo: no salt')
    cart = call('POST', path + '/items', payload, schema='Cart')
    line = path + '/items/' + cart['items'][0]['id']
    cart = call('PATCH', line, {'quantity': 3}, schema='Cart')
    assert cart['items'][0]['quantity'] == 3
    cart = call('DELETE', line, schema='Cart')
    assert cart['items'] == []
    payload['quantity'] = 2
    cart = call('POST', path + '/items', payload, schema='Cart')
    assert cart == call('GET', path, schema='Cart')
    call('GET', path, expected=401, override={'X-Guest-Session': headers['X-Guest-Session']})
    order_input = dict(cartId=cart['id'], cartRevision=cart['revision'], fulfillment={'type': 'pickup'})
    quote = call('POST', '/api/pricing/quote', order_input, schema='Quote')
    expected_total = 2 * (item['price']['amount'] + sum(o['priceAdjustment']['amount'] for o in options))
    assert quote['totals']['total'] == {'amount': expected_total, 'currency': 'USD'}
    headers['Idempotency-Key'] = 'demo-' + uuid.uuid4().hex
    body = dict(order=order_input, customer={'name': 'Synthetic Demo', 'email': 'demo@example.invalid', 'phone': '555-0100'})
    result = call('POST', '/api/checkout', body, expected=201, schema='CheckoutResult')
    assert result['payment']['status'] == 'paid'
    assert result == call('POST', '/api/checkout', body, expected=201, schema='CheckoutResult')
    confirmation_path = '/api/orders/' + result['orderId'] + '/confirmation'
    confirmation = call('GET', confirmation_path, schema='Order', override={'X-Order-Token': result['accessToken']})
    assert confirmation['status'] == 'confirmed' and confirmation['paymentStatus'] == 'paid'
    assert confirmation['totals'] == quote['totals']
    assert confirmation['items'][0]['specialInstructions'] == payload['specialInstructions']
    assert set(confirmation['items'][0]['optionIds']) == set(payload['optionIds'])
    payment = call('GET', '/api/orders/' + result['orderId'] + '/payment', override={'X-Order-Token': result['accessToken']})
    assert payment['status'] == 'paid'
    call('POST', path + '/items', payload, expected=409)
    with PostgresCartConnection().transaction(readonly=True) as connection:
        saved = connection.execute('''
            SELECT o.order_id, o.total_cents, o.order_status, c.status AS cart_status
            FROM customer_orders o JOIN carts c ON c.cart_id = o.cart_id WHERE o.public_id = %s
        ''', (result['orderId'],)).fetchone()
        assert saved['total_cents'] == expected_total and saved['order_status'] == 'confirmed' and saved['cart_status'] == 'checked_out'
        counts = connection.execute('''
            SELECT (SELECT count(*) FROM order_items WHERE order_id = %s) AS items,
                   (SELECT count(*) FROM order_item_options x JOIN order_items i ON i.order_item_id = x.order_item_id WHERE i.order_id = %s) AS options,
                   (SELECT count(*) FROM payments WHERE order_id = %s AND provider = 'simulated' AND payment_status = 'paid') AS payments
        ''', (saved['order_id'], saved['order_id'], saved['order_id'])).fetchone()
        assert counts['items'] == 1 and counts['options'] == len(options) and counts['payments'] == 1
    print('PASS: menu, cart CRUD, totals, checkout replay, confirmation, simulated payment and Neon rows')
    print('Order ID: ' + result['orderId'])
    print('Total: ' + str(expected_total) + ' USD cents')
    print('Synthetic order retained for your demo; no real payment occurred.')


if __name__ == '__main__':
    verify()
