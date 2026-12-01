import hashlib
import hmac
import secrets
import uuid

from ..errors import Forbidden, InvalidRequest, NotFound, Unauthorized, ValidationFailed
from ..models import Cart, CartItem, OwnerRef
from ..ports import CartRepository, MenuRepository


class CartService:
    def __init__(self, carts: CartRepository, menu: MenuRepository):
        self.carts = carts
        self.menu = menu

    def create(self, owner: OwnerRef) -> tuple[Cart, str]:
        token = secrets.token_urlsafe(32)
        cart = Cart(id=str(uuid.uuid4()), access_token_hash=self._hash(token), owner=owner)
        self.carts.create(cart, owner)
        return cart, token

    def get_authorized(self, cart_id: str, token: str | None, owner: OwnerRef) -> Cart:
        cart = self.carts.get_by_public_id(cart_id)
        if cart is None:
            raise NotFound("Cart not found")
        if cart.owner != owner:
            raise Forbidden("Cart belongs to a different customer or guest session")
        if not token:
            raise Unauthorized("Cart access token is required")
        if not hmac.compare_digest(cart.access_token_hash, self._hash(token)):
            raise Forbidden("Cart access token is invalid")
        return cart

    def add_item(self, cart_id: str, token: str | None, owner: OwnerRef, payload: dict) -> Cart:
        cart = self.get_authorized(cart_id, token, owner)
        menu_item_id = self._required_string(payload, "menuItemId")
        quantity = self._quantity(payload.get("quantity"))
        option_ids = self._options(payload.get("optionIds", []))
        instructions = self._instructions(payload.get("specialInstructions"))
        self._validate_menu_selection(menu_item_id, option_ids)
        item = CartItem(
            id=str(uuid.uuid4()),
            menu_item_id=menu_item_id,
            quantity=quantity,
            option_ids=option_ids,
            special_instructions=instructions,
        )
        return self._save(cart, cart.items + (item,))

    def update_quantity(self, cart_id: str, item_id: str, token: str | None, owner: OwnerRef, quantity: object) -> Cart:
        cart = self.get_authorized(cart_id, token, owner)
        quantity = self._quantity(quantity)
        found = False
        updated = []
        for item in cart.items:
            if item.id == item_id:
                found = True
                updated.append(CartItem(item.id, item.menu_item_id, quantity, item.option_ids, item.special_instructions))
            else:
                updated.append(item)
        if not found:
            raise NotFound("Cart item not found")
        return self._save(cart, tuple(updated))

    def remove_item(self, cart_id: str, item_id: str, token: str | None, owner: OwnerRef) -> Cart:
        cart = self.get_authorized(cart_id, token, owner)
        updated = tuple(item for item in cart.items if item.id != item_id)
        if len(updated) == len(cart.items):
            raise NotFound("Cart item not found")
        return self._save(cart, updated)

    def clear(self, cart_id: str, token: str | None, owner: OwnerRef) -> Cart:
        cart = self.get_authorized(cart_id, token, owner)
        return self._save(cart, ())

    def _save(self, cart: Cart, items: tuple[CartItem, ...]) -> Cart:
        updated = cart.with_items(items)
        self.carts.save_by_public_id(updated, cart.revision)
        return updated

    def _validate_menu_selection(self, menu_item_id: str, option_ids: tuple[str, ...]) -> None:
        item = self.menu.get(menu_item_id)
        if item is None:
            raise ValidationFailed("Menu item does not exist")
        if not item.available:
            raise ValidationFailed("Menu item is unavailable")
        invalid = set(option_ids) - item.option_ids
        if invalid:
            raise ValidationFailed("One or more customizations are invalid")

    @staticmethod
    def _required_string(payload: dict, name: str) -> str:
        value = payload.get(name)
        if not isinstance(value, str) or not value.strip():
            raise InvalidRequest(f"{name} must be a non-empty string")
        return value.strip()

    @staticmethod
    def _quantity(value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 99:
            raise InvalidRequest("quantity must be an integer between 1 and 99")
        return value

    @staticmethod
    def _options(value: object) -> tuple[str, ...]:
        if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value):
            raise InvalidRequest("optionIds must be an array of non-empty strings")
        if len(value) != len(set(value)):
            raise InvalidRequest("optionIds must not contain duplicates")
        return tuple(value)

    @staticmethod
    def _instructions(value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or len(value) > 500:
            raise InvalidRequest("specialInstructions must be a string of at most 500 characters")
        return value.strip() or None

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()
