from datetime import UTC, datetime, timedelta

from .errors import InvalidRequest, Unauthorized, ValidationFailed
from .services.cart import CartService
from .services.pricing import PricingService
from .services.validation import OrderValidationService
from .services.fulfillment import FulfillmentService
from .services.orders import CheckoutService, OrderService
from .ports import MenuRepository


class MenuController:
    def __init__(self, menu: MenuRepository):
        self.menu = menu

    def list(self, _request: dict) -> tuple[int, dict]:
        return 200, {"items": [self._item(item) for item in self.menu.list()]}

    def availability(self, request: dict) -> tuple[int, dict]:
        item = self.menu.get(request["params"]["itemId"])
        if item is None:
            from .errors import NotFound
            raise NotFound("Menu item not found")
        return 200, {"itemId": item.id, "available": item.available}

    @staticmethod
    def _item(item) -> dict:
        result = {"id": item.id, "name": item.name, "price": item.price.to_dict(), "available": item.available}
        if item.category_id is not None:
            result["category"] = {"id": item.category_id, "name": item.category_name}
        result["customizations"] = [option.to_dict() for option in item.customizations]
        return result


class CartController:
    def __init__(self, carts: CartService):
        self.carts = carts

    def create(self, _request: dict) -> tuple[int, dict]:
        if _request["body"]:
            raise InvalidRequest("Cart ownership is derived from trusted authentication or guest session context; request body is not allowed")
        cart, token = self.carts.create(self._owner(_request))
        return 201, {"cart": cart.to_dict(), "accessToken": token}

    def get(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.get_authorized(request["params"]["cartId"], request["cart_token"], self._owner(request))
        return 200, cart.to_dict()

    def add(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.add_item(request["params"]["cartId"], request["cart_token"], self._owner(request), request["body"])
        return 200, cart.to_dict()

    def update(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.update_quantity(
            request["params"]["cartId"], request["params"]["itemId"], request["cart_token"], self._owner(request), request["body"].get("quantity")
        )
        return 200, cart.to_dict()

    def remove(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.remove_item(request["params"]["cartId"], request["params"]["itemId"], request["cart_token"], self._owner(request))
        return 200, cart.to_dict()

    def clear(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.clear(request["params"]["cartId"], request["cart_token"], self._owner(request))
        return 200, cart.to_dict()

    @staticmethod
    def _owner(request: dict):
        owner = request["auth"].owner
        if owner is None:
            raise Unauthorized("Authenticated customer or secure guest session is required")
        return owner


class PricingController:
    def __init__(self, carts: CartService, pricing: PricingService, validation: OrderValidationService):
        self.carts = carts
        self.pricing = pricing
        self.validation = validation

    def quote(self, request: dict) -> tuple[int, dict]:
        order = self._order(request["body"])
        cart = self.carts.get_authorized(order["cartId"], request["cart_token"], CartController._owner(request))
        result = self.validation.validate(cart, order.get("cartRevision"), order.get("fulfillment"))
        if not result.valid:
            raise ValidationFailed(result.issues[0]["message"])
        totals = self.pricing.calculate(cart, order["fulfillment"]["type"])
        return 200, {
            "totals": totals.to_dict(),
            "cartRevision": cart.revision,
            "expiresAt": (datetime.now(UTC) + timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
        }

    def validate(self, request: dict) -> tuple[int, dict]:
        order = self._order(request["body"])
        cart = self.carts.get_authorized(order["cartId"], request["cart_token"], CartController._owner(request))
        return 200, self.validation.validate(cart, order.get("cartRevision"), order.get("fulfillment")).to_dict()

    @staticmethod
    def _order(body: object) -> dict:
        if not isinstance(body, dict):
            raise InvalidRequest("Request body must be an object")
        if not isinstance(body.get("cartId"), str) or not body["cartId"]:
            raise InvalidRequest("cartId must be a non-empty string")
        return body


class FulfillmentController:
    def __init__(self, fulfillment: FulfillmentService):
        self.fulfillment = fulfillment

    def validate(self, request: dict) -> tuple[int, dict]:
        result = self.fulfillment.validate(request["body"])
        fee = self.fulfillment.fee(request["body"]) if result.valid else self.fulfillment.fee({"type": "pickup"})
        return 200, {"valid": result.valid, "fee": fee.to_dict(), "issues": result.issues}


class CheckoutController:
    def __init__(self, checkout: CheckoutService):
        self.checkout = checkout

    def create(self, request: dict) -> tuple[int, dict]:
        owner = CartController._owner(request)
        order, access_token = self.checkout.checkout(
            request["body"], request["idempotency_key"], request["cart_token"], owner
        )
        result = {
            "orderId": order.id,
            "payment": {"status": order.payment_status.value},
        }
        if order.payment_reference:
            result["payment"]["sessionReference"] = order.payment_reference
        result["accessToken"] = access_token
        return 201, result


class OrderController:
    def __init__(self, orders: OrderService):
        self.orders = orders

    def get(self, request: dict) -> tuple[int, dict]:
        return 200, self.orders.get_authorized(request["params"]["orderId"], request["auth"], request["order_token"]).to_dict()

    def history(self, request: dict) -> tuple[int, dict]:
        return 200, {"orders": [order.to_dict() for order in self.orders.list_for_customer(request["auth"])]}

    def payment(self, request: dict) -> tuple[int, dict]:
        return 200, self.orders.payment_status(request["params"]["orderId"], request["auth"], request["order_token"])

    def retry_payment(self, request: dict) -> tuple[int, dict]:
        order = self.orders.retry_payment(
            request["params"]["orderId"], request["auth"], request["order_token"], request["idempotency_key"]
        )
        return 200, {"orderId": order.id, "status": order.payment_status.value}

    def tracking(self, request: dict) -> tuple[int, dict]:
        order = self.orders.get_authorized(request["params"]["orderId"], request["auth"], request["order_token"])
        return 200, {"orderId": order.id, "status": order.status.value, "updatedAt": order.updated_at}

    def cancel(self, request: dict) -> tuple[int, dict]:
        reason = request["body"].get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise InvalidRequest("Cancellation reason is required")
        return 200, self.orders.cancel(request["params"]["orderId"], request["auth"], request["order_token"], reason.strip()).to_dict()

    def staff_list(self, request: dict) -> tuple[int, dict]:
        return 200, {"orders": [order.to_dict() for order in self.orders.staff_orders(request["auth"])]}

    def staff_status(self, request: dict) -> tuple[int, dict]:
        body = request["body"]
        if not isinstance(body.get("status"), str) or not isinstance(body.get("expectedStatus"), str):
            raise InvalidRequest("status and expectedStatus are required")
        order = self.orders.staff_transition(
            request["params"]["orderId"], body["expectedStatus"], body["status"], request["auth"]
        )
        return 200, order.to_dict()
