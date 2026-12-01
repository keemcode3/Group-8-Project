from typing import Callable, Protocol

from .models import AuthContext, Cart, CheckoutClaim, Order, OrderStatus, OwnerRef, PaymentResult, PaymentStatus, MenuItem


class MenuRepository(Protocol):
    def get(self, item_id: str) -> MenuItem | None: ...

    def list(self) -> list[MenuItem]: ...

    def get_customizations(self, item_public_id: str) -> frozenset[str] | None: ...


class CartRepository(Protocol):
    """Resolve public string IDs internally; never expose database integer keys."""

    def create(self, cart: Cart, owner: OwnerRef) -> None: ...

    def get_by_public_id(self, cart_public_id: str) -> Cart | None: ...

    def save_by_public_id(self, cart: Cart, expected_revision: int) -> None: ...


class OrderRepository(Protocol):
    """Atomic persistence boundary implemented by the database developer.

    All IDs are public string IDs. Implementations may resolve internal integer
    keys privately. begin_checkout must atomically reserve the idempotency key and
    insert the pending order with item/price snapshots, returning the original
    order on retries. Payment/status updates must use optimistic versions.
    """

    def begin_checkout(
        self, cart_public_id: str, expected_revision: int, idempotency_key: str,
        request_fingerprint: str, owner: OwnerRef,
        build_order: Callable[[Cart, MenuRepository], Order],
    ) -> CheckoutClaim:
        """Replay first; otherwise lock/authorize active cart and compare revision.

        Call build_order with the locked cart and transaction-scoped menu view.
        Atomically persist its order/snapshots/history/key and consume the cart.
        Callback errors roll back everything. No provider calls inside this unit.
        See docs/backend/PERSISTENCE_HANDOFF.md for the complete adapter contract.
        """
        ...

    def get_by_public_id(self, order_public_id: str) -> Order | None: ...

    def list_for_owner(self, owner: OwnerRef) -> list[Order]: ...

    def list_confirmed_for_staff(self) -> list[Order]: ...

    def record_payment(self, order_public_id: str, result: PaymentResult, expected_version: int) -> Order: ...

    def transition_status(self, order_public_id: str, expected: OrderStatus, target: OrderStatus, expected_version: int) -> Order: ...

    def cancel(self, order_public_id: str, reason: str, expected_version: int) -> Order: ...

    def status_history(self, order_public_id: str) -> list[dict]: ...

    def update_estimate(self, order_public_id: str, estimated_completion_at: str, expected_version: int) -> Order: ...


class PaymentRepository(Protocol):
    """Durable payment attempts; provider calls remain in PaymentGateway.

    No raw card data. Attempt keys are scoped to an order. Matching retries return
    the existing result; mismatching retries raise Conflict.
    """

    def reserve_attempt(self, order_public_id: str, attempt_key: str) -> bool: ...

    def record_result(self, order_public_id: str, attempt_key: str, result: PaymentResult) -> None: ...

    def get_result(self, order_public_id: str, attempt_key: str) -> PaymentResult | None: ...


class PaymentGateway(Protocol):
    """Provider adapter boundary; implementations must never accept raw card data."""

    def initiate(self, order: Order, idempotency_key: str) -> PaymentResult: ...

    def verify(self, payment_reference: str) -> PaymentResult: ...

    def get_status(self, payment_reference: str) -> PaymentResult: ...


class Authenticator(Protocol):
    """Derive identity from trusted middleware/session state, never request body IDs."""

    def authenticate(self, environ: dict) -> AuthContext: ...
