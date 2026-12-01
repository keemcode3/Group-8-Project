from ..models import Cart, ValidationResult
from ..ports import MenuRepository


class OrderValidationService:
    def __init__(self, menu: MenuRepository):
        self.menu = menu

    def validate(self, cart: Cart, cart_revision: object, fulfillment: object) -> ValidationResult:
        issues: list[dict] = []
        if isinstance(cart_revision, bool) or not isinstance(cart_revision, int) or cart_revision < 0:
            issues.append(self._issue("INVALID_CART_REVISION", "cartRevision must be a nonnegative integer"))
        elif cart_revision != cart.revision:
            issues.append(self._issue("STALE_CART", "The cart changed after this request was prepared"))
        if not cart.items:
            issues.append(self._issue("EMPTY_CART", "The cart must contain at least one item"))
        for item in cart.items:
            menu_item = self.menu.get(item.menu_item_id)
            if menu_item is None:
                issues.append(self._issue("MENU_ITEM_NOT_FOUND", f"Menu item {item.menu_item_id} no longer exists"))
            elif not menu_item.available:
                issues.append(self._issue("MENU_ITEM_UNAVAILABLE", f"Menu item {item.menu_item_id} is unavailable"))
            elif set(item.option_ids) - menu_item.option_ids:
                issues.append(self._issue("INVALID_CUSTOMIZATION", f"Menu item {item.menu_item_id} has invalid options"))
        if not isinstance(fulfillment, dict) or fulfillment.get("type") not in {"pickup", "delivery"}:
            issues.append(self._issue("INVALID_FULFILLMENT", "fulfillment type must be pickup or delivery"))
        elif fulfillment["type"] == "delivery" and not isinstance(fulfillment.get("address"), dict):
            issues.append(self._issue("DELIVERY_ADDRESS_REQUIRED", "Delivery requires an address"))
        elif fulfillment["type"] == "delivery":
            address = fulfillment["address"]
            required = ("line1", "city", "region", "postalCode", "country")
            if any(not isinstance(address.get(field), str) or not address[field].strip() for field in required):
                issues.append(self._issue("INVALID_DELIVERY_ADDRESS", "Delivery address is incomplete"))
        return ValidationResult(issues)

    @staticmethod
    def _issue(code: str, message: str) -> dict:
        return {"code": code, "message": message}
