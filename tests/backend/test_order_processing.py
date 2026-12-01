import io
import json
import unittest
from pathlib import Path

from backend.retrobites.adapters.in_memory import (
    InMemoryAuthenticator,
    InMemoryCartRepository,
    InMemoryMenuRepository,
    InMemoryOrderRepository,
    MockPaymentGateway,
)
from backend.retrobites.app import create_app
from backend.retrobites.config import OperationsConfig, PricingConfig, SecurityConfig
from backend.retrobites.errors import Forbidden, ValidationFailed
from backend.retrobites.models import AuthContext, MenuItem, Money, OrderStatus, OwnerKind, OwnerRef, PaymentStatus
from backend.retrobites.services.cart import CartService
from backend.retrobites.services.fulfillment import FulfillmentService
from backend.retrobites.services.orders import CheckoutService, OrderService
from backend.retrobites.services.pricing import PricingService
from backend.retrobites.services.validation import OrderValidationService
from tools.integration import check as contract_check


ROOT = Path(__file__).resolve().parents[2]


def menu():
    return InMemoryMenuRepository([MenuItem("burger", "Burger", Money(1000, "USD"), option_ids=frozenset({"no-onion"}))])


def checkout_payload(cart, fulfillment=None):
    return {
        "order": {
            "cartId": cart.id,
            "cartRevision": cart.revision,
            "fulfillment": fulfillment or {"type": "pickup"},
        },
        "customer": {"name": "Test Customer", "email": "test@example.com", "phone": "555-0100"},
    }


class OrderProcessingUnitTests(unittest.TestCase):
    def setUp(self):
        self.owner = OwnerRef(OwnerKind.GUEST, "guest-1")
        self.menu = menu()
        self.carts_repo = InMemoryCartRepository()
        self.orders_repo = InMemoryOrderRepository()
        self.payments = MockPaymentGateway()
        self.carts = CartService(self.carts_repo, self.menu)
        self.cart, self.cart_token = self.carts.create(self.owner)
        self.cart = self.carts.add_item(self.cart.id, self.cart_token, self.owner, {"menuItemId": "burger", "quantity": 2, "specialInstructions": "x" * 500})
        pricing_config = PricingConfig(tax_rate_basis_points=1000, delivery_fee=300)
        self.checkout = CheckoutService(
            self.carts,
            PricingService(self.menu, pricing_config),
            OrderValidationService(self.menu),
            FulfillmentService(pricing_config, OperationsConfig(pickup_estimate_minutes=15, delivery_estimate_minutes=40)),
            self.orders_repo,
            self.payments,
            b"test-secret-that-is-at-least-32-bytes",
        )

    def test_successful_checkout_creates_snapshots_and_confirms_paid_order(self):
        order, token = self.checkout.checkout(checkout_payload(self.cart), "key-1", self.cart_token, self.owner)
        self.assertEqual(order.status, OrderStatus.CONFIRMED)
        self.assertEqual(order.payment_status, PaymentStatus.PAID)
        self.assertEqual(order.items[0].name, "Burger")
        self.assertEqual(order.items[0].unit_price.amount, 1000)
        self.assertEqual(order.items[0].special_instructions, "x" * 500)
        self.assertTrue(token)
        self.assertTrue(order.estimated_completion_at)

    def test_duplicate_checkout_returns_same_order_and_charges_once(self):
        first, first_token = self.checkout.checkout(checkout_payload(self.cart), "same-key", self.cart_token, self.owner)
        second, second_token = self.checkout.checkout(checkout_payload(self.cart), "same-key", self.cart_token, self.owner)
        self.assertEqual(first.id, second.id)
        self.assertEqual(first_token, second_token)
        self.assertEqual(self.payments.calls, 1)

    def test_reused_idempotency_key_with_different_payload_is_rejected(self):
        self.checkout.checkout(checkout_payload(self.cart), "same-key", self.cart_token, self.owner)
        changed = checkout_payload(self.cart)
        changed["customer"]["name"] = "Different Customer"
        from backend.retrobites.errors import Conflict
        with self.assertRaises(Conflict):
            self.checkout.checkout(changed, "same-key", self.cart_token, self.owner)

    def test_failed_payment_does_not_confirm_order(self):
        self.payments.status = PaymentStatus.FAILED
        order, _ = self.checkout.checkout(checkout_payload(self.cart), "failed-key", self.cart_token, self.owner)
        self.assertEqual(order.status, OrderStatus.PENDING_PAYMENT)
        self.assertEqual(order.payment_status, PaymentStatus.FAILED)

    def test_failed_payment_can_be_retried_idempotently(self):
        self.payments.status = PaymentStatus.FAILED
        order, token = self.checkout.checkout(checkout_payload(self.cart), "failed-key", self.cart_token, self.owner)
        self.payments.status = PaymentStatus.PAID
        service = OrderService(self.orders_repo, self.payments)
        retried = service.retry_payment(order.id, AuthContext(self.owner), token, "retry-key")
        self.assertEqual((retried.status, retried.payment_status), (OrderStatus.CONFIRMED, PaymentStatus.PAID))

    def test_special_instructions_over_500_characters_are_rejected(self):
        cart, token = self.carts.create(self.owner)
        from backend.retrobites.errors import InvalidRequest
        for value in ("x" * 501, " " * 501):
            with self.subTest(value=value[:1]), self.assertRaises(InvalidRequest):
                self.carts.add_item(cart.id, token, self.owner, {"menuItemId": "burger", "quantity": 1, "specialInstructions": value})

    def test_pickup_and_delivery_state_machines(self):
        pickup, _ = self.checkout.checkout(checkout_payload(self.cart), "pickup", self.cart_token, self.owner)
        staff = AuthContext(OwnerRef(OwnerKind.CUSTOMER, "staff-user"), frozenset({"staff"}))
        service = OrderService(self.orders_repo, self.payments)
        pickup = service.staff_transition(pickup.id, "confirmed", "accepted", staff)
        pickup = service.staff_transition(pickup.id, "accepted", "preparing", staff)
        pickup = service.staff_transition(pickup.id, "preparing", "ready_for_pickup", staff)
        pickup = service.staff_transition(pickup.id, "ready_for_pickup", "picked_up", staff)
        pickup = service.staff_transition(pickup.id, "picked_up", "completed", staff)
        self.assertEqual(pickup.status, OrderStatus.COMPLETED)

        cart, token = self.carts.create(self.owner)
        cart = self.carts.add_item(cart.id, token, self.owner, {"menuItemId": "burger", "quantity": 1})
        delivery = {"type": "delivery", "address": {"line1": "1 Main", "city": "Test", "region": "NY", "postalCode": "10001", "country": "US"}}
        order, _ = self.checkout.checkout(checkout_payload(cart, delivery), "delivery", token, self.owner)
        order = service.staff_transition(order.id, "confirmed", "accepted", staff)
        order = service.staff_transition(order.id, "accepted", "preparing", staff)
        order = service.staff_transition(order.id, "preparing", "out_for_delivery", staff)
        order = service.staff_transition(order.id, "out_for_delivery", "delivered", staff)
        order = service.staff_transition(order.id, "delivered", "completed", staff)
        self.assertEqual(order.status, OrderStatus.COMPLETED)

    def test_invalid_transition_and_nonstaff_update_are_rejected(self):
        order, _ = self.checkout.checkout(checkout_payload(self.cart), "transition", self.cart_token, self.owner)
        service = OrderService(self.orders_repo, self.payments)
        with self.assertRaises(Forbidden):
            service.staff_transition(order.id, "confirmed", "accepted", AuthContext(self.owner))
        staff = AuthContext(None, frozenset({"staff"}))
        with self.assertRaises(ValidationFailed):
            service.staff_transition(order.id, "confirmed", "completed", staff)

    def test_order_owner_is_enforced(self):
        order, token = self.checkout.checkout(checkout_payload(self.cart), "owner", self.cart_token, self.owner)
        service = OrderService(self.orders_repo, self.payments)
        other = AuthContext(OwnerRef(OwnerKind.CUSTOMER, "someone-else"))
        with self.assertRaises(Forbidden):
            service.get_authorized(order.id, other, None)
        self.assertEqual(service.get_authorized(order.id, AuthContext(None), token).id, order.id)

    def test_owned_order_can_be_cancelled_before_preparation(self):
        order, token = self.checkout.checkout(checkout_payload(self.cart), "cancel", self.cart_token, self.owner)
        service = OrderService(self.orders_repo, self.payments)
        cancelled = service.cancel(order.id, AuthContext(self.owner), token, "Changed plans")
        self.assertEqual(cancelled.status, OrderStatus.CANCELLED)
        self.assertEqual(cancelled.cancellation_reason, "Changed plans")
        self.assertEqual(cancelled.payment_status, PaymentStatus.PAID)


class OrderProcessingHttpTests(unittest.TestCase):
    def setUp(self):
        self.payments = MockPaymentGateway()
        self.app = create_app(
            menu_repository=menu(),
            cart_repository=InMemoryCartRepository(),
            order_repository=InMemoryOrderRepository(),
            payment_gateway=self.payments,
            authenticator=InMemoryAuthenticator(
                guest_sessions={"guest-secret": "guest-1"},
                bearer_tokens={
                    "staff-secret": AuthContext(None, frozenset({"staff"})),
                    "customer-secret": AuthContext(OwnerRef(OwnerKind.CUSTOMER, "customer-1")),
                },
            ),
            pricing_config=PricingConfig(tax_rate_basis_points=1000, delivery_fee=300),
            operations_config=OperationsConfig(),
            security_config=SecurityConfig(b"test-secret-that-is-at-least-32-bytes"),
        )

    def request(self, method, path, body=None, *, guest=True, bearer=None, cart_token=None, order_token=None, idempotency=None):
        raw = json.dumps(body).encode() if body is not None else b""
        environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw)}
        if guest:
            environ["HTTP_X_GUEST_SESSION"] = "guest-secret"
        if bearer:
            environ["HTTP_AUTHORIZATION"] = f"Bearer {bearer}"
        if cart_token:
            environ["HTTP_X_CART_TOKEN"] = cart_token
        if order_token:
            environ["HTTP_X_ORDER_TOKEN"] = order_token
        if idempotency:
            environ["HTTP_IDEMPOTENCY_KEY"] = idempotency
        response = {}
        def start(status, headers):
            response["status"] = int(status.split()[0])
        payload = json.loads(b"".join(self.app(environ, start)))
        return response["status"], payload

    def create_cart_with_item(self):
        _, created = self.request("POST", "/api/carts")
        cart, token = created["cart"], created["accessToken"]
        _, cart = self.request("POST", f"/api/carts/{cart['id']}/items", {"menuItemId": "burger", "quantity": 1}, cart_token=token)
        return cart, token

    def test_cart_owner_cannot_be_selected_by_request_body(self):
        status, _ = self.request("POST", "/api/carts", {"customerId": "someone-else"})
        self.assertEqual(status, 400)
        status, created = self.request("POST", "/api/carts", guest=False, bearer="customer-secret")
        self.assertEqual(status, 201)
        self.assertNotIn("owner", created["cart"])

    def test_checkout_confirmation_payment_tracking_and_staff_flow(self):
        cart, cart_token = self.create_cart_with_item()
        payload = {"order": {"cartId": cart["id"], "cartRevision": cart["revision"], "fulfillment": {"type": "pickup"}}, "customer": {"name": "T", "email": "t@example.com", "phone": "555"}}
        status, checkout = self.request("POST", "/api/checkout", payload, cart_token=cart_token, idempotency="http-key")
        self.assertEqual(status, 201)
        order_id, order_token = checkout["orderId"], checkout["accessToken"]
        self.assertEqual(self.request("GET", f"/api/orders/{order_id}/payment", order_token=order_token)[1]["status"], "paid")
        _, confirmation = self.request("GET", f"/api/orders/{order_id}/confirmation", order_token=order_token)
        self.assertEqual(confirmation["status"], "confirmed")
        spec = contract_check.load(ROOT / "contracts/openapi.json")
        self.assertEqual([], contract_check.validate_value(spec, {"$ref": "#/components/schemas/Order"}, confirmation))
        self.assertEqual([], contract_check.validate_value(spec, {"$ref": "#/components/schemas/CheckoutResult"}, checkout))
        self.assertEqual(self.request("GET", f"/api/orders/{order_id}/tracking", order_token=order_token)[0], 200)
        status, history = self.request("GET", "/api/orders")
        self.assertEqual((status, [item["id"] for item in history["orders"]]), (200, [order_id]))
        status, orders = self.request("GET", "/api/staff/orders", guest=False, bearer="staff-secret")
        self.assertEqual((status, len(orders["orders"])), (200, 1))
        status, updated = self.request("PATCH", f"/api/staff/orders/{order_id}/status", {"expectedStatus": "confirmed", "status": "accepted"}, guest=False, bearer="staff-secret")
        self.assertEqual((status, updated["status"]), (200, "accepted"))


if __name__ == "__main__":
    unittest.main()
