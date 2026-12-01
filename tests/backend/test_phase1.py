import io
import json
import unittest

from backend.retrobites.adapters.in_memory import InMemoryAuthenticator, InMemoryCartRepository, InMemoryMenuRepository, InMemoryOrderRepository, MockPaymentGateway
from backend.retrobites.app import create_app
from backend.retrobites.config import OperationsConfig, PricingConfig, SecurityConfig
from backend.retrobites.errors import Forbidden, InvalidRequest, ValidationFailed
from backend.retrobites.models import Money, MenuItem, OwnerKind, OwnerRef
from backend.retrobites.services.cart import CartService
from backend.retrobites.services.pricing import PricingService
from backend.retrobites.services.validation import OrderValidationService


def menu_items() -> list[MenuItem]:
    return [
        MenuItem("burger", "Classic Burger", Money(1_000, "USD"), option_ids=frozenset({"no-onion", "extra-cheese"})),
        MenuItem("shake", "Shake", Money(500, "USD"), available=False),
    ]


class PhaseOneUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.menu = InMemoryMenuRepository(menu_items())
        self.repository = InMemoryCartRepository()
        self.carts = CartService(self.repository, self.menu)
        self.owner = OwnerRef(OwnerKind.GUEST, "guest-1")
        self.cart, self.token = self.carts.create(self.owner)

    def add_burger(self, quantity: int = 1):
        return self.carts.add_item(
            self.cart.id,
            self.token,
            self.owner,
            {"menuItemId": "burger", "quantity": quantity, "optionIds": ["no-onion"], "specialInstructions": "Cut in half"},
        )

    def test_add_item_uses_menu_identifier_and_supported_customizations(self):
        cart = self.add_burger(2)
        self.assertEqual(cart.items[0].quantity, 2)
        self.assertEqual(cart.items[0].special_instructions, "Cut in half")

    def test_rejects_missing_menu_item(self):
        with self.assertRaises(ValidationFailed):
            self.carts.add_item(self.cart.id, self.token, self.owner, {"menuItemId": "missing", "quantity": 1})

    def test_rejects_unavailable_menu_item(self):
        with self.assertRaises(ValidationFailed):
            self.carts.add_item(self.cart.id, self.token, self.owner, {"menuItemId": "shake", "quantity": 1})

    def test_rejects_invalid_customization(self):
        with self.assertRaises(ValidationFailed):
            self.carts.add_item(self.cart.id, self.token, self.owner, {"menuItemId": "burger", "quantity": 1, "optionIds": ["raw-egg"]})

    def test_rejects_boolean_zero_and_fractional_quantities(self):
        for value in (True, 0, 1.5):
            with self.subTest(value=value), self.assertRaises(InvalidRequest):
                self.carts.add_item(self.cart.id, self.token, self.owner, {"menuItemId": "burger", "quantity": value})

    def test_update_and_remove_item(self):
        cart = self.add_burger()
        item_id = cart.items[0].id
        cart = self.carts.update_quantity(cart.id, item_id, self.token, self.owner, 3)
        self.assertEqual(cart.items[0].quantity, 3)
        self.assertEqual(self.carts.remove_item(cart.id, item_id, self.token, self.owner).items, ())

    def test_clear_cart(self):
        cart = self.add_burger()
        self.assertEqual(self.carts.clear(cart.id, self.token, self.owner).items, ())

    def test_cart_access_token_is_required(self):
        with self.assertRaises(Forbidden):
            self.carts.get_authorized(self.cart.id, "wrong-token", self.owner)

    def test_cart_is_bound_to_trusted_owner(self):
        other = OwnerRef(OwnerKind.GUEST, "guest-2")
        with self.assertRaises(Forbidden):
            self.carts.get_authorized(self.cart.id, self.token, other)

    def test_pricing_uses_integer_cents_and_configurable_policy(self):
        cart = self.add_burger(2)
        pricing = PricingService(self.menu, PricingConfig(tax_rate_basis_points=825, delivery_fee=350, discount_amount=100))
        totals = pricing.calculate(cart, "delivery")
        self.assertEqual(totals.subtotal.amount, 2_000)
        self.assertEqual(totals.discount.amount, 100)
        self.assertEqual(totals.tax.amount, 157)
        self.assertEqual(totals.delivery_fee.amount, 350)
        self.assertEqual(totals.total.amount, 2_407)

    def test_money_rejects_negative_and_noninteger_values(self):
        for value in (-1, 1.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Money(value, "USD")

    def test_pickup_has_no_delivery_fee(self):
        cart = self.add_burger()
        totals = PricingService(self.menu, PricingConfig(delivery_fee=350)).calculate(cart, "pickup")
        self.assertEqual(totals.delivery_fee.amount, 0)

    def test_validation_reports_empty_cart(self):
        result = OrderValidationService(self.menu).validate(self.cart, 0, {"type": "pickup"})
        self.assertFalse(result.valid)
        self.assertEqual(result.issues[0]["code"], "EMPTY_CART")

    def test_validation_reports_stale_revision_and_missing_delivery_address(self):
        cart = self.add_burger()
        result = OrderValidationService(self.menu).validate(cart, 0, {"type": "delivery"})
        self.assertEqual({issue["code"] for issue in result.issues}, {"STALE_CART", "DELIVERY_ADDRESS_REQUIRED"})

    def test_validation_reports_incomplete_delivery_address(self):
        cart = self.add_burger()
        result = OrderValidationService(self.menu).validate(cart, cart.revision, {"type": "delivery", "address": {"line1": "1 Main"}})
        self.assertEqual([issue["code"] for issue in result.issues], ["INVALID_DELIVERY_ADDRESS"])


class PhaseOneHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        carts = InMemoryCartRepository()
        menu_repo = InMemoryMenuRepository(menu_items())
        self.app = create_app(
            menu_repository=menu_repo,
            cart_repository=carts,
            order_repository=InMemoryOrderRepository(carts, menu_repo),
            payment_gateway=MockPaymentGateway(),
            authenticator=InMemoryAuthenticator(guest_sessions={"guest-secret": "guest-1"}),
            pricing_config=PricingConfig(tax_rate_basis_points=1_000, delivery_fee=250),
            operations_config=OperationsConfig(),
            security_config=SecurityConfig(b"test-secret-that-is-at-least-32-bytes"),
        )

    def request(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        raw = json.dumps(body).encode() if body is not None else b""
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path,
            "CONTENT_LENGTH": str(len(raw)),
            "wsgi.input": io.BytesIO(raw),
            "HTTP_X_GUEST_SESSION": "guest-secret",
        }
        if token:
            environ["HTTP_X_CART_TOKEN"] = token
        response = {}

        def start_response(status, headers):
            response["status"] = int(status.split()[0])
            response["headers"] = dict(headers)

        payload = json.loads(b"".join(self.app(environ, start_response)))
        return response["status"], payload

    def create_cart(self):
        status, payload = self.request("POST", "/api/carts")
        self.assertEqual(status, 201)
        return payload["cart"], payload["accessToken"]

    def test_cart_http_lifecycle(self):
        cart, token = self.create_cart()
        status, cart = self.request("POST", f"/api/carts/{cart['id']}/items", {"menuItemId": "burger", "quantity": 2}, token)
        self.assertEqual(status, 200)
        item_id = cart["items"][0]["id"]
        status, cart = self.request("PATCH", f"/api/carts/{cart['id']}/items/{item_id}", {"quantity": 3}, token)
        self.assertEqual((status, cart["items"][0]["quantity"]), (200, 3))
        status, cart = self.request("DELETE", f"/api/carts/{cart['id']}/items/{item_id}", token=token)
        self.assertEqual((status, cart["items"]), (200, []))

    def test_quote_recalculates_trusted_price(self):
        cart, token = self.create_cart()
        _, cart = self.request("POST", f"/api/carts/{cart['id']}/items", {"menuItemId": "burger", "quantity": 2}, token)
        request = {"cartId": cart["id"], "cartRevision": cart["revision"], "fulfillment": {"type": "delivery", "address": {"line1": "1 Main", "city": "X", "region": "NY", "postalCode": "10001", "country": "US"}}}
        status, quote = self.request("POST", "/api/pricing/quote", request, token)
        self.assertEqual(status, 200)
        self.assertEqual(quote["totals"]["total"], {"amount": 2_450, "currency": "USD"})

    def test_validation_endpoint_reports_empty_cart(self):
        cart, token = self.create_cart()
        status, result = self.request("POST", "/api/orders/validate", {"cartId": cart["id"], "cartRevision": 0, "fulfillment": {"type": "pickup"}}, token)
        self.assertEqual(status, 200)
        self.assertFalse(result["valid"])

    def test_http_errors_do_not_expose_stack_traces(self):
        cart, _ = self.create_cart()
        status, payload = self.request("GET", f"/api/carts/{cart['id']}")
        self.assertEqual(status, 401)
        self.assertNotIn("traceback", json.dumps(payload).lower())


if __name__ == "__main__":
    unittest.main()
