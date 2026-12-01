import hashlib
import hmac
import base64
import uuid
import json
from datetime import UTC, datetime

from ..errors import Conflict, Forbidden, InvalidRequest, NotFound, Unauthorized, ValidationFailed
from ..models import (
    AuthContext,
    Order,
    OrderItemSnapshot,
    OrderStatus,
    OwnerRef,
    PaymentStatus,
)
from ..ports import OrderRepository, PaymentGateway
from .cart import CartService
from .fulfillment import FulfillmentService
from .pricing import PricingService
from .validation import OrderValidationService


class CheckoutService:
    def __init__(
        self,
        carts: CartService,
        pricing: PricingService,
        validation: OrderValidationService,
        fulfillment: FulfillmentService,
        orders: OrderRepository,
        payments: PaymentGateway,
        order_token_secret: bytes,
    ):
        self.carts = carts
        self.pricing = pricing
        self.validation = validation
        self.fulfillment = fulfillment
        self.orders = orders
        self.payments = payments
        self.order_token_secret = order_token_secret

    def checkout(self, payload: dict, idempotency_key: str | None, cart_token: str | None, owner: OwnerRef) -> tuple[Order, str | None]:
        if not idempotency_key or len(idempotency_key) > 200:
            raise InvalidRequest("A valid Idempotency-Key header is required")
        order_input = payload.get("order") if isinstance(payload, dict) else None
        customer = payload.get("customer") if isinstance(payload, dict) else None
        self._validate_customer(customer)
        if not isinstance(order_input, dict) or not isinstance(order_input.get("cartId"), str):
            raise InvalidRequest("order.cartId is required")
        cart = self.carts.get_authorized(order_input["cartId"], cart_token, owner)
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

        def build_order(cart, menu):
            validation = OrderValidationService(menu).validate(cart, order_input.get("cartRevision"), order_input.get("fulfillment"))
            if not validation.valid:
                raise ValidationFailed(validation.issues[0]["message"])
            fulfillment = order_input["fulfillment"]
            fulfillment_result = self.fulfillment.validate(fulfillment)
            if not fulfillment_result.valid:
                raise ValidationFailed(fulfillment_result.issues[0]["message"])
            totals = PricingService(menu, self.pricing.config).calculate(cart, fulfillment["type"])
            order_id = str(uuid.uuid4())
            access_token = self._token(order_id)
            snapshots = tuple(
                OrderItemSnapshot(
                    item.menu_item_id,
                    menu.get(item.menu_item_id).name,
                    menu.get(item.menu_item_id).price,
                    item.quantity,
                    item.option_ids,
                    item.special_instructions,
                    str(uuid.uuid4()),
                    tuple(option for option in menu.get(item.menu_item_id).customizations if option.id in item.option_ids),
                )
                for item in cart.items
            )
            pending = Order(
                id=order_id,
                owner=owner,
                access_token_hash=self._hash(access_token),
                items=snapshots,
                totals=totals,
                fulfillment=fulfillment,
                customer={key: customer[key].strip() for key in ("name", "email", "phone")},
                estimated_completion_at=self.fulfillment.estimated_completion_at(fulfillment),
                updated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            )
            return pending

        claim = self.orders.begin_checkout(
            cart.id, order_input.get("cartRevision"), idempotency_key,
            fingerprint, owner, build_order,
        )
        order = claim.order
        if order.payment_status == PaymentStatus.PENDING:
            initiated = self.payments.initiate(order, f"checkout:{order.id}:initial")
            verified = self.payments.verify(initiated.reference)
            try:
                order = self.orders.record_payment(order.id, verified, order.version)
            except Conflict:
                # Another identical checkout may have applied this verified result.
                current = self.orders.get_by_public_id(order.id)
                if current is None or current.payment_reference != verified.reference or current.payment_status != verified.status:
                    raise
                order = current
        return order, self._token(order.id)

    def _token(self, order_id: str) -> str:
        digest = hmac.new(self.order_token_secret, order_id.encode("utf-8"), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    @staticmethod
    def _validate_customer(customer: object) -> None:
        if not isinstance(customer, dict):
            raise InvalidRequest("customer is required")
        for key in ("name", "email", "phone"):
            if not isinstance(customer.get(key), str) or not customer[key].strip():
                raise InvalidRequest(f"customer.{key} is required")
        if "@" not in customer["email"] or len(customer["email"]) > 254:
            raise InvalidRequest("customer.email is invalid")
        if len(customer["phone"]) > 50:
            raise InvalidRequest("customer.phone is invalid")

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()


class OrderService:
    PICKUP_TRANSITIONS = {
        OrderStatus.CONFIRMED: {OrderStatus.ACCEPTED},
        OrderStatus.ACCEPTED: {OrderStatus.PREPARING},
        OrderStatus.PREPARING: {OrderStatus.READY_FOR_PICKUP},
        OrderStatus.READY_FOR_PICKUP: {OrderStatus.PICKED_UP},
        OrderStatus.PICKED_UP: {OrderStatus.COMPLETED},
    }
    DELIVERY_TRANSITIONS = {
        OrderStatus.CONFIRMED: {OrderStatus.ACCEPTED},
        OrderStatus.ACCEPTED: {OrderStatus.PREPARING},
        OrderStatus.PREPARING: {OrderStatus.OUT_FOR_DELIVERY},
        OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
        OrderStatus.DELIVERED: {OrderStatus.COMPLETED},
    }

    def __init__(self, orders: OrderRepository, payments: PaymentGateway):
        self.orders = orders
        self.payments = payments

    def get_authorized(self, public_id: str, context: AuthContext, access_token: str | None) -> Order:
        order = self._get(public_id)
        if context.owner == order.owner:
            return order
        if order.owner.kind.value == "guest" and access_token and hmac.compare_digest(order.access_token_hash, CheckoutService._hash(access_token)):
            return order
        raise Forbidden("Order belongs to a different customer or guest session")

    def list_for_customer(self, context: AuthContext) -> list[Order]:
        if context.owner is None:
            raise Unauthorized("Customer or guest session is required")
        return self.orders.list_for_owner(context.owner)

    def payment_status(self, public_id: str, context: AuthContext, access_token: str | None) -> dict:
        order = self.get_authorized(public_id, context, access_token)
        if not order.payment_reference:
            return {"orderId": order.id, "status": order.payment_status.value}
        status = self.payments.get_status(order.payment_reference)
        return {"orderId": order.id, "status": status.status.value}

    def retry_payment(self, public_id: str, context: AuthContext, access_token: str | None, idempotency_key: str | None) -> Order:
        if not idempotency_key or len(idempotency_key) > 200:
            raise InvalidRequest("A valid Idempotency-Key header is required")
        order = self.get_authorized(public_id, context, access_token)
        if order.payment_status != PaymentStatus.FAILED or order.status != OrderStatus.PENDING_PAYMENT:
            raise Conflict("Only failed pending payments can be retried")
        initiated = self.payments.initiate(order, f"retry:{order.id}:{idempotency_key}")
        verified = self.payments.verify(initiated.reference)
        return self.orders.record_payment(order.id, verified, order.version)

    def cancel(self, public_id: str, context: AuthContext, access_token: str | None, reason: str) -> Order:
        order = self.get_authorized(public_id, context, access_token)
        if order.status not in {OrderStatus.CONFIRMED, OrderStatus.ACCEPTED}:
            raise Conflict("Order can no longer be cancelled")
        return self.orders.cancel(order.id, reason, order.version)

    def staff_orders(self, context: AuthContext) -> list[Order]:
        self._require_staff(context)
        return self.orders.list_confirmed_for_staff()

    def staff_transition(self, public_id: str, expected: str, target: str, context: AuthContext) -> Order:
        self._require_staff(context)
        order = self._get(public_id)
        try:
            expected_state, target_state = OrderStatus(expected), OrderStatus(target)
        except ValueError as exc:
            raise InvalidRequest("Unknown order status") from exc
        if order.status != expected_state:
            raise Conflict("expectedStatus does not match current status")
        transitions = self.PICKUP_TRANSITIONS if order.fulfillment["type"] == "pickup" else self.DELIVERY_TRANSITIONS
        if target_state not in transitions.get(expected_state, set()):
            raise ValidationFailed("Order status transition is not allowed")
        return self.orders.transition_status(order.id, expected_state, target_state, order.version)

    def _get(self, public_id: str) -> Order:
        order = self.orders.get_by_public_id(public_id)
        if order is None:
            raise NotFound("Order not found")
        return order

    @staticmethod
    def _require_staff(context: AuthContext) -> None:
        if not context.is_staff:
            raise Forbidden("Staff authorization is required")
