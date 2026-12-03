import json
import re
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from typing import Callable

from .config import OperationsConfig, PricingConfig, SecurityConfig
from .controllers import CartController, CheckoutController, FulfillmentController, MenuController, OrderController, PricingController
from .errors import BackendError, InvalidRequest, NotFound
from .ports import Authenticator, CartRepository, MenuRepository, OrderRepository, PaymentGateway
from .services.cart import CartService
from .services.pricing import PricingService
from .services.validation import OrderValidationService
from .services.fulfillment import FulfillmentService
from .services.orders import CheckoutService, OrderService


Handler = Callable[[dict], tuple[int, dict]]


@dataclass(frozen=True)
class Route:
    method: str
    pattern: re.Pattern
    handler: Handler


class RetroBitesApp:
    def __init__(
        self,
        authenticator: Authenticator,
        menu_controller: MenuController,
        cart_controller: CartController | None,
        pricing_controller: PricingController | None,
        fulfillment_controller: FulfillmentController | None,
        checkout_controller: CheckoutController | None,
        order_controller: OrderController | None,
    ):
        self.authenticator = authenticator
        self.routes = [
            Route("GET", re.compile(r"^/api/menu$"), menu_controller.list),
            Route("GET", re.compile(r"^/api/menu/items/(?P<itemId>[^/]+)/availability$"), menu_controller.availability),
        ]
        if cart_controller is None:
            return
        self.routes += [
            Route("POST", re.compile(r"^/api/carts$"), cart_controller.create),
            Route("GET", re.compile(r"^/api/carts/(?P<cartId>[^/]+)$"), cart_controller.get),
            Route("POST", re.compile(r"^/api/carts/(?P<cartId>[^/]+)/items$"), cart_controller.add),
            Route("PATCH", re.compile(r"^/api/carts/(?P<cartId>[^/]+)/items/(?P<itemId>[^/]+)$"), cart_controller.update),
            Route("DELETE", re.compile(r"^/api/carts/(?P<cartId>[^/]+)/items/(?P<itemId>[^/]+)$"), cart_controller.remove),
        ]
        if pricing_controller is not None:
            self.routes += [
                Route("POST", re.compile(r"^/api/pricing/quote$"), pricing_controller.quote),
                Route("POST", re.compile(r"^/api/orders/validate$"), pricing_controller.validate),
            ]
        if fulfillment_controller is not None:
            self.routes += [Route("POST", re.compile(r"^/api/fulfillment/validate$"), fulfillment_controller.validate)]
        if checkout_controller is not None:
            self.routes += [Route("POST", re.compile(r"^/api/checkout$"), checkout_controller.create)]
        if order_controller is not None:
            self.routes += [
                Route("GET", re.compile(r"^/api/orders$"), order_controller.history),
                Route("GET", re.compile(r"^/api/orders/(?P<orderId>[^/]+)/payment$"), order_controller.payment),
                Route("POST", re.compile(r"^/api/orders/(?P<orderId>[^/]+)/payment/retry$"), order_controller.retry_payment),
                Route("GET", re.compile(r"^/api/orders/(?P<orderId>[^/]+)/confirmation$"), order_controller.get),
                Route("GET", re.compile(r"^/api/orders/(?P<orderId>[^/]+)/tracking$"), order_controller.tracking),
                Route("POST", re.compile(r"^/api/orders/(?P<orderId>[^/]+)/cancel$"), order_controller.cancel),
                Route("GET", re.compile(r"^/api/staff/orders$"), order_controller.staff_list),
                Route("PATCH", re.compile(r"^/api/staff/orders/(?P<orderId>[^/]+)/status$"), order_controller.staff_status),
            ]

    def __call__(self, environ: dict, start_response: Callable) -> list[bytes]:
        request_id = str(uuid.uuid4())
        try:
            method = environ.get("REQUEST_METHOD", "GET").upper()
            path = environ.get("PATH_INFO", "")
            route, params = self._match(method, path)
            request = {
                "params": params,
                "body": self._read_json(environ),
                "cart_token": environ.get("HTTP_X_CART_TOKEN"),
                "order_token": environ.get("HTTP_X_ORDER_TOKEN"),
                "idempotency_key": environ.get("HTTP_IDEMPOTENCY_KEY"),
                "auth": self.authenticator.authenticate(environ),
                "request_id": request_id,
            }
            status, payload = route.handler(request)
        except BackendError as error:
            status = error.status
            payload = {"code": error.code, "message": error.message, "requestId": request_id}
        except Exception:
            status = 500
            payload = {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred", "requestId": request_id}
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        start_response(f"{status} {HTTPStatus(status).phrase}", [("Content-Type", "application/json"), ("Content-Length", str(len(data))), ("X-Request-Id", request_id)])
        return [data]

    def _match(self, method: str, path: str) -> tuple[Route, dict]:
        for route in self.routes:
            match = route.pattern.fullmatch(path)
            if match and route.method == method:
                return route, match.groupdict()
        raise NotFound("Route or method is not supported")

    @staticmethod
    def _read_json(environ: dict) -> dict:
        raw_length = environ.get("CONTENT_LENGTH", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise InvalidRequest("Content-Length is invalid") from exc
        if length == 0:
            return {}
        if length > 1_000_000:
            raise InvalidRequest("Request body is too large")
        try:
            value = json.loads(environ["wsgi.input"].read(length))
        except (KeyError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise InvalidRequest("Request body must contain valid JSON") from exc
        if not isinstance(value, dict):
            raise InvalidRequest("Request body must be a JSON object")
        return value


def create_app(
    *,
    menu_repository: MenuRepository,
    cart_repository: CartRepository,
    order_repository: OrderRepository,
    payment_gateway: PaymentGateway,
    authenticator: Authenticator,
    pricing_config: PricingConfig,
    operations_config: OperationsConfig,
    security_config: SecurityConfig,
) -> RetroBitesApp:
    """Build the app from explicit ports; production must supply real adapters."""

    cart_service = CartService(cart_repository, menu_repository)
    validation_service = OrderValidationService(menu_repository)
    pricing_service = PricingService(menu_repository, pricing_config)
    fulfillment_service = FulfillmentService(pricing_config, operations_config)
    order_service = OrderService(order_repository, payment_gateway)
    return RetroBitesApp(
        authenticator,
        MenuController(menu_repository),
        CartController(cart_service),
        PricingController(cart_service, pricing_service, validation_service),
        FulfillmentController(fulfillment_service),
        CheckoutController(
            CheckoutService(
                cart_service,
                pricing_service,
                validation_service,
                fulfillment_service,
                order_repository,
                payment_gateway,
                security_config.order_token_secret,
            )
        ),
        OrderController(order_service),
    )
