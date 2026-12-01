from ..config import PricingConfig
from ..errors import ValidationFailed
from ..models import Cart, Money, Totals
from ..ports import MenuRepository


class PricingService:
    def __init__(self, menu: MenuRepository, config: PricingConfig):
        self.menu = menu
        self.config = config

    def calculate(self, cart: Cart, fulfillment_type: str) -> Totals:
        subtotal = 0
        for cart_item in cart.items:
            menu_item = self.menu.get(cart_item.menu_item_id)
            if menu_item is None:
                raise ValidationFailed("A cart item no longer exists")
            if not menu_item.available:
                raise ValidationFailed("A cart item is unavailable")
            if menu_item.price.currency != self.config.currency:
                raise ValidationFailed("Menu currency does not match pricing configuration")
            subtotal += menu_item.price.amount * cart_item.quantity

        discount = min(self.config.discount_amount, subtotal)
        taxable = subtotal - discount
        tax = (taxable * self.config.tax_rate_basis_points + 5_000) // 10_000
        delivery_fee = self.config.delivery_fee if fulfillment_type == "delivery" else 0
        total = taxable + tax + delivery_fee
        money = lambda amount: Money(amount, self.config.currency)
        return Totals(money(subtotal), money(discount), money(tax), money(delivery_fee), money(total))
