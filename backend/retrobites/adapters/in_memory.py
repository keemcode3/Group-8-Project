from threading import RLock

from dataclasses import replace
from datetime import UTC, datetime
import hmac
import hashlib
import json
from copy import deepcopy

from ..errors import Conflict
from ..models import (
    AuthContext,
    Cart,
    CheckoutClaim,
    MenuItem,
    Order,
    OrderStatus,
    OwnerKind,
    OwnerRef,
    PaymentResult,
    PaymentStatus,
)


class InMemoryMenuRepository:
    """Test adapter; never use as production persistence."""

    def __init__(self, items: list[MenuItem] | None = None):
        self._items = {item.id: item for item in (items or [])}

    def get(self, item_id: str) -> MenuItem | None:
        return self._items.get(item_id)

    def list(self) -> list[MenuItem]:
        return list(self._items.values())

    def get_customizations(self, item_public_id: str) -> frozenset[str] | None:
        item = self.get(item_public_id)
        return item.option_ids if item else None


class InMemoryCartRepository:
    """Thread-safe test adapter with optimistic revision checks."""

    def __init__(self):
        self._carts: dict[str, Cart] = {}
        self._lock = RLock()

    def create(self, cart: Cart, owner: OwnerRef) -> None:
        with self._lock:
            if cart.owner != owner:
                raise Conflict("Cart owner does not match trusted owner context")
            if cart.id in self._carts:
                raise Conflict("Cart already exists")
            self._carts[cart.id] = cart

    def get_by_public_id(self, cart_public_id: str) -> Cart | None:
        with self._lock:
            return self._carts.get(cart_public_id)

    def save_by_public_id(self, cart: Cart, expected_revision: int) -> None:
        with self._lock:
            current = self._carts.get(cart.id)
            if current is None or current.checked_out or current.owner != cart.owner or current.revision != expected_revision:
                raise Conflict("Cart was modified by another request")
            self._carts[cart.id] = cart


class InMemoryOrderRepository:
    """Atomic test double; PostgreSQL must provide equivalent transaction semantics."""

    def __init__(self, carts: InMemoryCartRepository, menu: InMemoryMenuRepository):
        self.carts = carts
        self.menu = menu
        self._orders: dict[str, Order] = {}
        self._history: dict[str, list[dict]] = {}
        self._idempotency: dict[tuple[OwnerRef, str], tuple[str, str]] = {}
        self._lock = RLock()

    def begin_checkout(self, cart_public_id, expected_revision, idempotency_key,
                       request_fingerprint, owner, build_order) -> CheckoutClaim:
        with self.carts._lock, self._lock:
            key = (owner, idempotency_key)
            existing = self._idempotency.get(key)
            if existing:
                existing_id, existing_fingerprint = existing
                if not hmac.compare_digest(existing_fingerprint, request_fingerprint):
                    raise Conflict("Idempotency key was already used for a different checkout request")
                return CheckoutClaim(self._orders[existing_id], False)
            cart = self.carts._carts.get(cart_public_id)
            if (cart is None or cart.owner != owner or cart.checked_out
                    or isinstance(expected_revision, bool) or not isinstance(expected_revision, int)
                    or cart.revision != expected_revision):
                raise Conflict("Cart is missing, consumed, stale or owned by another identity")
            order = build_order(cart, deepcopy(self.menu))
            if order.owner != owner or order.id in self._orders:
                raise Conflict("Order identity or ownership conflicts with persistence state")
            self.carts._carts[cart.id] = replace(cart, checked_out=True, revision=cart.revision + 1)
            self._orders[order.id] = order
            self._history[order.id] = [{"status": order.status.value, "at": order.updated_at}]
            self._idempotency[key] = (order.id, request_fingerprint)
            return CheckoutClaim(order, True)

    def get_by_public_id(self, order_public_id: str) -> Order | None:
        with self._lock:
            return self._orders.get(order_public_id)

    def list_for_owner(self, owner: OwnerRef) -> list[Order]:
        with self._lock:
            return [order for order in self._orders.values() if order.owner == owner]

    def list_confirmed_for_staff(self) -> list[Order]:
        with self._lock:
            return [order for order in self._orders.values() if order.status != OrderStatus.PENDING_PAYMENT]

    def record_payment(self, order_public_id: str, result: PaymentResult, expected_version: int) -> Order:
        with self._lock:
            order = self._checked(order_public_id, expected_version)
            status = OrderStatus.CONFIRMED if result.status == PaymentStatus.PAID else order.status
            updated = replace(
                order,
                payment_status=result.status,
                payment_reference=result.reference,
                status=status,
                updated_at=self._now(),
                version=order.version + 1,
            )
            self._orders[order.id] = updated
            if updated.status != order.status:
                self._history[order.id].append({"status": updated.status.value, "at": updated.updated_at})
            return updated

    def transition_status(self, order_public_id: str, expected: OrderStatus, target: OrderStatus, expected_version: int) -> Order:
        with self._lock:
            order = self._checked(order_public_id, expected_version)
            if order.status != expected:
                raise Conflict("Order status changed before this request")
            updated = replace(order, status=target, updated_at=self._now(), version=order.version + 1)
            self._orders[order.id] = updated
            self._history[order.id].append({"status": target.value, "at": updated.updated_at})
            return updated

    def cancel(self, order_public_id: str, reason: str, expected_version: int) -> Order:
        with self._lock:
            order = self._checked(order_public_id, expected_version)
            updated = replace(
                order,
                status=OrderStatus.CANCELLED,
                cancellation_reason=reason,
                updated_at=self._now(),
                version=order.version + 1,
            )
            self._orders[order.id] = updated
            self._history[order.id].append({"status": updated.status.value, "at": updated.updated_at})
            return updated

    def status_history(self, order_public_id: str) -> list[dict]:
        with self._lock:
            return [dict(entry) for entry in self._history.get(order_public_id, [])]

    def update_estimate(self, order_public_id: str, estimated_completion_at: str, expected_version: int) -> Order:
        with self._lock:
            order = self._checked(order_public_id, expected_version)
            updated = replace(order, estimated_completion_at=estimated_completion_at, updated_at=self._now(), version=order.version + 1)
            self._orders[order.id] = updated
            return updated

    def _checked(self, public_id: str, expected_version: int) -> Order:
        order = self._orders.get(public_id)
        if order is None:
            raise Conflict("Order does not exist")
        if order.version != expected_version:
            raise Conflict("Order was modified by another request")
        return order

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class InMemoryAuthenticator:
    """Test double mapping opaque credentials to trusted contexts."""

    def __init__(self, *, guest_sessions: dict[str, str] | None = None, bearer_tokens: dict[str, AuthContext] | None = None):
        self.guest_sessions = guest_sessions or {}
        self.bearer_tokens = bearer_tokens or {}

    def authenticate(self, environ: dict) -> AuthContext:
        authorization = environ.get("HTTP_AUTHORIZATION", "")
        if authorization.startswith("Bearer "):
            context = self.bearer_tokens.get(authorization[7:])
            if context:
                return context
        guest_token = environ.get("HTTP_X_GUEST_SESSION")
        subject = self.guest_sessions.get(guest_token)
        if subject:
            return AuthContext(OwnerRef(OwnerKind.GUEST, subject))
        return AuthContext(None)


class MockPaymentGateway:
    """Clearly labeled deterministic payment test double; never a real transaction."""

    def __init__(self, status: PaymentStatus = PaymentStatus.PAID):
        self.status = status
        self.calls = 0
        self._results: dict[str, PaymentResult] = {}
        self._idempotency: dict[tuple[str, str], PaymentResult] = {}
        self._lock = RLock()

    def initiate(self, order: Order, idempotency_key: str) -> PaymentResult:
        with self._lock:
            key = (order.id, idempotency_key)
            if key in self._idempotency:
                return self._idempotency[key]
            self.calls += 1
            identity = json.dumps(key, separators=(",", ":")).encode("utf-8")
            reference = "mock_" + hashlib.sha256(identity).hexdigest()
            result = PaymentResult(self.status, reference)
            self._results[reference] = result
            self._idempotency[key] = result
            return result

    def verify(self, payment_reference: str) -> PaymentResult:
        return self._results[payment_reference]

    def get_status(self, payment_reference: str) -> PaymentResult:
        return self._results[payment_reference]
