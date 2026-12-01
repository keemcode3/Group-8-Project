from datetime import UTC, datetime, timedelta

from .errors import InvalidRequest, ValidationFailed
from .services.cart import CartService
from .services.pricing import PricingService
from .services.validation import OrderValidationService


class CartController:
    def __init__(self, carts: CartService):
        self.carts = carts

    def create(self, _request: dict) -> tuple[int, dict]:
        cart, token = self.carts.create()
        return 201, {"cart": cart.to_dict(), "accessToken": token}

    def get(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.get_authorized(request["params"]["cartId"], request["cart_token"])
        return 200, cart.to_dict()

    def add(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.add_item(request["params"]["cartId"], request["cart_token"], request["body"])
        return 200, cart.to_dict()

    def update(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.update_quantity(
            request["params"]["cartId"], request["params"]["itemId"], request["cart_token"], request["body"].get("quantity")
        )
        return 200, cart.to_dict()

    def remove(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.remove_item(request["params"]["cartId"], request["params"]["itemId"], request["cart_token"])
        return 200, cart.to_dict()

    def clear(self, request: dict) -> tuple[int, dict]:
        cart = self.carts.clear(request["params"]["cartId"], request["cart_token"])
        return 200, cart.to_dict()


class PricingController:
    def __init__(self, carts: CartService, pricing: PricingService, validation: OrderValidationService):
        self.carts = carts
        self.pricing = pricing
        self.validation = validation

    def quote(self, request: dict) -> tuple[int, dict]:
        order = self._order(request["body"])
        cart = self.carts.get_authorized(order["cartId"], request["cart_token"])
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
        cart = self.carts.get_authorized(order["cartId"], request["cart_token"])
        return 200, self.validation.validate(cart, order.get("cartRevision"), order.get("fulfillment")).to_dict()

    @staticmethod
    def _order(body: object) -> dict:
        if not isinstance(body, dict):
            raise InvalidRequest("Request body must be an object")
        if not isinstance(body.get("cartId"), str) or not body["cartId"]:
            raise InvalidRequest("cartId must be a non-empty string")
        return body
