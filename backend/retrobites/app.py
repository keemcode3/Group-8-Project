import json
import re
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from typing import Callable

from .config import PricingConfig
from .controllers import CartController, PricingController
from .errors import BackendError, InvalidRequest, NotFound
from .ports import CartRepository, MenuRepository
from .services.cart import CartService
from .services.pricing import PricingService
from .services.validation import OrderValidationService


Handler = Callable[[dict], tuple[int, dict]]


@dataclass(frozen=True)
class Route:
    method: str
    pattern: re.Pattern
    handler: Handler


class RetroBitesApp:
    def __init__(self, cart_controller: CartController, pricing_controller: PricingController):
        self.routes = [
            Route("POST", re.compile(r"^/api/carts$"), cart_controller.create),
            Route("GET", re.compile(r"^/api/carts/(?P<cartId>[^/]+)$"), cart_controller.get),
            Route("POST", re.compile(r"^/api/carts/(?P<cartId>[^/]+)/items$"), cart_controller.add),
            Route("PATCH", re.compile(r"^/api/carts/(?P<cartId>[^/]+)/items/(?P<itemId>[^/]+)$"), cart_controller.update),
            Route("DELETE", re.compile(r"^/api/carts/(?P<cartId>[^/]+)/items/(?P<itemId>[^/]+)$"), cart_controller.remove),
            Route("POST", re.compile(r"^/api/pricing/quote$"), pricing_controller.quote),
            Route("POST", re.compile(r"^/api/orders/validate$"), pricing_controller.validate),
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


def create_app(*, menu_repository: MenuRepository, cart_repository: CartRepository, pricing_config: PricingConfig) -> RetroBitesApp:
    """Build the app from explicit ports; production must supply real adapters."""

    cart_service = CartService(cart_repository, menu_repository)
    validation_service = OrderValidationService(menu_repository)
    return RetroBitesApp(
        CartController(cart_service),
        PricingController(cart_service, PricingService(menu_repository, pricing_config), validation_service),
    )
