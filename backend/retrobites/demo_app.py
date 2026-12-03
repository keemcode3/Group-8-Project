"""One-command college demo: Neon menu/cart/orders with simulated payment."""
import hashlib
import os
import re

from .adapters.postgres import PostgresMenuRepository
from .adapters.postgres_cart import PostgresCartConnection, PostgresCartRepository
from .adapters.postgres_order import PostgresOrderRepository
from .app import RetroBitesApp
from .cart_app import PostgresGuestAuthenticator
from .config import OperationsConfig, PricingConfig
from .controllers import CartController, CheckoutController, MenuController, OrderController, PricingController
from .models import PaymentResult, PaymentStatus
from .services.cart import CartService
from .services.fulfillment import FulfillmentService
from .services.orders import CheckoutService, OrderService
from .services.pricing import PricingService
from .services.validation import OrderValidationService

DEMO_GUEST_TOKEN = 'retrobites-class-demo-guest-token-2026'


class SimulatedPaymentGateway:
    """Deterministic and stateless: no cards, network, provider or real charges."""
    def initiate(self, order, idempotency_key):
        reference = 'simulated_' + hashlib.sha256((order.id + ':' + idempotency_key).encode()).hexdigest()
        return PaymentResult(PaymentStatus.PAID, reference)

    def verify(self, reference):
        if not re.fullmatch(r'simulated_[0-9a-f]{64}', reference):
            raise ValueError('Unknown simulated payment reference')
        return PaymentResult(PaymentStatus.PAID, reference)

    get_status = verify


def prepare_demo_guest(connections, token):
    """Create/reuse only the demo session; no migrations or catalog changes."""
    digest = hashlib.sha256(token.encode()).hexdigest()
    with connections.transaction() as connection:
        # Fail before fixture creation if required existing migrations are absent.
        connection.execute('SELECT source_cart_public_id, source_cart_revision, order_version, cancellation_reason FROM customer_orders LIMIT 0')
        connection.execute('SELECT source_menu_item_public_id, snapshot_currency, special_instructions FROM order_items LIMIT 0')
        connection.execute('SELECT source_option_public_id, option_id FROM order_item_options LIMIT 0')
        connection.execute('SELECT public_id, attempt_key, attempt_status FROM payments LIMIT 0')
        connection.execute('SELECT credential_digest FROM cart_access_credentials LIMIT 0')
        connection.execute('SELECT credential_digest FROM order_access_credentials LIMIT 0')
        connection.execute('''
            INSERT INTO guest_sessions (public_id, token_hash, expires_at)
            VALUES (%s,%s,now() + interval '30 days')
            ON CONFLICT (token_hash) DO UPDATE SET expires_at = now() + interval '30 days'
        ''', ('demo-' + digest, digest))


class DemoCors:
    def __init__(self, app, origin):
        self.app, self.origin = app, origin

    def __call__(self, environ, start_response):
        allowed = environ.get('HTTP_ORIGIN') == self.origin
        def respond(status, headers):
            headers = list(headers) + [('Vary', 'Origin')]
            if allowed:
                headers += [('Access-Control-Allow-Origin', self.origin),
                            ('Access-Control-Allow-Methods', 'GET, POST, PATCH, DELETE, OPTIONS'),
                            ('Access-Control-Allow-Headers', 'Content-Type, X-Guest-Session, X-Cart-Token, X-Order-Token, Idempotency-Key')]
            start_response(status, headers)
        if environ.get('REQUEST_METHOD') == 'OPTIONS':
            respond('204 No Content', [('Content-Length', '0')])
            return [b'']
        return self.app(environ, respond)


def create_demo_app(database_url=None, *, guest_token=DEMO_GUEST_TOKEN, authenticator=None,
                    frontend_origin='http://localhost:5173'):
    connections = PostgresCartConnection(database_url)
    menu = PostgresMenuRepository(connections)
    carts = CartService(PostgresCartRepository(connections), menu)
    orders = PostgresOrderRepository(connections)
    payments = SimulatedPaymentGateway()
    pricing = PricingService(menu, PricingConfig())
    validation = OrderValidationService(menu)
    fulfillment = FulfillmentService(PricingConfig(), OperationsConfig())
    secret = hashlib.sha256(('retrobites-demo-orders:' + guest_token).encode()).digest()
    app = RetroBitesApp(authenticator or PostgresGuestAuthenticator(connections), MenuController(menu),
                        CartController(carts), PricingController(carts, pricing, validation), None,
                        CheckoutController(CheckoutService(carts, pricing, validation, fulfillment, orders, payments, secret)),
                        OrderController(OrderService(orders, payments)))
    # Reuse controllers but expose only the MVP order confirmation/payment reads.
    order_handlers = {'get', 'payment'}
    app.routes = [route for route in app.routes
                  if not isinstance(route.handler.__self__, OrderController) or route.handler.__name__ in order_handlers]
    return DemoCors(app, frontend_origin)


if __name__ == '__main__':
    from wsgiref.simple_server import make_server

    token = os.environ.get('RETROBITES_DEMO_GUEST_TOKEN', DEMO_GUEST_TOKEN)
    prepare_demo_guest(PostgresCartConnection(), token)
    app = create_demo_app(guest_token=token,
                         frontend_origin=os.environ.get('RETROBITES_FRONTEND_ORIGIN', 'http://localhost:5173'))
    print('RetroBites demo: http://127.0.0.1:8000 — Neon storage, simulated payments only', flush=True)
    with make_server('127.0.0.1', 8000, app) as server:
        server.serve_forever()
