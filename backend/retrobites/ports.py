from typing import Protocol

from .models import Cart, MenuItem


class MenuRepository(Protocol):
    def get(self, item_id: str) -> MenuItem | None: ...

    def list(self) -> list[MenuItem]: ...


class CartRepository(Protocol):
    def create(self, cart: Cart) -> None: ...

    def get(self, cart_id: str) -> Cart | None: ...

    def save(self, cart: Cart, expected_revision: int) -> None: ...
