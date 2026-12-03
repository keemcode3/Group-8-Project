"""Menu/cart/quote composition. Checkout and payment routes stay disabled."""
import hashlib
import hmac
import os

from .adapters.postgres import PostgresMenuRepository
from .adapters.postgres_cart import PostgresCartConnection, PostgresCartRepository
from .app import RetroBitesApp
from .config import PricingConfig
from .controllers import CartController, MenuController, PricingController
from .models import AuthContext, OwnerKind, OwnerRef
from .services.cart import CartService
from .services.pricing import PricingService
from .services.validation import OrderValidationService


class PostgresGuestAuthenticator:
    """Authenticate pre-issued guest sessions; customer auth is injected middleware."""
    def __init__(self, connections):
        self.connections = connections

    def authenticate(self, environ):
        token = environ.get('HTTP_X_GUEST_SESSION')
        if not token:
            return AuthContext(None)
        digest = hashlib.sha256(token.encode('utf-8')).hexdigest()
        with self.connections.transaction(readonly=True) as connection:
            row = connection.execute('SELECT public_id FROM guest_sessions WHERE token_hash = %s AND expires_at > now()',
                                     (digest,)).fetchone()
        return AuthContext(OwnerRef(OwnerKind.GUEST, row['public_id'])) if row else AuthContext(None)


class LocalCustomerAuthenticator(PostgresGuestAuthenticator):
    """Explicit local verification only; not a production login/token issuer."""
    def __init__(self, connections, subject, token):
        super().__init__(connections)
        if not subject or not token or len(token) < 32:
            raise ValueError('Local customer public ID and token (at least 32 characters) are required')
        self.subject, self.token = subject, token

    def authenticate(self, environ):
        authorization = environ.get('HTTP_AUTHORIZATION', '')
        if authorization.startswith('Bearer ') and hmac.compare_digest(authorization[7:].encode(), self.token.encode()):
            with self.connections.transaction(readonly=True) as connection:
                row = connection.execute('SELECT public_id FROM app_users WHERE public_id = %s AND is_active',
                                         (self.subject,)).fetchone()
            return AuthContext(OwnerRef(OwnerKind.CUSTOMER, row['public_id'])) if row else AuthContext(None)
        return super().authenticate(environ)


def create_cart_app(database_url=None, *, authenticator=None, pricing_config=None):
    connections = PostgresCartConnection(database_url)
    menu = PostgresMenuRepository(connections)
    carts = CartService(PostgresCartRepository(connections), menu)
    return RetroBitesApp(authenticator if authenticator is not None else PostgresGuestAuthenticator(connections),
                         MenuController(menu), CartController(carts),
                         PricingController(carts, PricingService(menu, pricing_config or PricingConfig()),
                                           OrderValidationService(menu)), None, None, None)


if __name__ == '__main__':
    from wsgiref.simple_server import make_server

    auth = None
    if os.environ.get('RETROBITES_LOCAL_CUSTOMER_AUTH') == '1':
        auth = LocalCustomerAuthenticator(PostgresCartConnection(),
                    os.environ.get('RETROBITES_LOCAL_CUSTOMER_PUBLIC_ID'),
                    os.environ.get('RETROBITES_LOCAL_CUSTOMER_TOKEN'))
    with make_server('127.0.0.1', 8000, create_cart_app(authenticator=auth)) as server:
        server.serve_forever()
