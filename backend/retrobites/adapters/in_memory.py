from threading import RLock

from ..errors import Conflict
from ..models import Cart, MenuItem


class InMemoryMenuRepository:
    """Test adapter; never use as production persistence."""

    def __init__(self, items: list[MenuItem] | None = None):
        self._items = {item.id: item for item in (items or [])}

    def get(self, item_id: str) -> MenuItem | None:
        return self._items.get(item_id)

    def list(self) -> list[MenuItem]:
        return list(self._items.values())


class InMemoryCartRepository:
    """Thread-safe test adapter with optimistic revision checks."""

    def __init__(self):
        self._carts: dict[str, Cart] = {}
        self._lock = RLock()

    def create(self, cart: Cart) -> None:
        with self._lock:
            if cart.id in self._carts:
                raise Conflict("Cart already exists")
            self._carts[cart.id] = cart

    def get(self, cart_id: str) -> Cart | None:
        with self._lock:
            return self._carts.get(cart_id)

    def save(self, cart: Cart, expected_revision: int) -> None:
        with self._lock:
            current = self._carts.get(cart.id)
            if current is None or current.revision != expected_revision:
                raise Conflict("Cart was modified by another request")
            self._carts[cart.id] = cart
