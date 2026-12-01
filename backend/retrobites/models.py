from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Money:
    amount: int
    currency: str

    def __post_init__(self) -> None:
        if isinstance(self.amount, bool) or not isinstance(self.amount, int) or self.amount < 0:
            raise ValueError("money amount must be a nonnegative integer")
        if not isinstance(self.currency, str) or not self.currency.strip():
            raise ValueError("money currency must be a non-empty string")

    def to_dict(self) -> dict:
        return {"amount": self.amount, "currency": self.currency}


@dataclass(frozen=True)
class MenuItem:
    id: str
    name: str
    price: Money
    available: bool = True
    option_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.id or not self.name:
            raise ValueError("menu item id and name are required")


@dataclass(frozen=True)
class CartItem:
    id: str
    menu_item_id: str
    quantity: int
    option_ids: tuple[str, ...] = ()
    special_instructions: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity < 1:
            raise ValueError("cart item quantity must be a positive integer")

    def to_dict(self) -> dict:
        result = {
            "id": self.id,
            "menuItemId": self.menu_item_id,
            "quantity": self.quantity,
            "optionIds": list(self.option_ids),
        }
        if self.special_instructions is not None:
            result["specialInstructions"] = self.special_instructions
        return result


@dataclass(frozen=True)
class Cart:
    id: str
    access_token_hash: str
    items: tuple[CartItem, ...] = ()
    revision: int = 0

    def with_items(self, items: tuple[CartItem, ...]) -> "Cart":
        return replace(self, items=items, revision=self.revision + 1)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "items": [item.to_dict() for item in self.items],
            "revision": self.revision,
        }


@dataclass(frozen=True)
class Fulfillment:
    type: str
    address: dict | None = None
    requested_time: str | None = None


@dataclass(frozen=True)
class Totals:
    subtotal: Money
    discount: Money
    tax: Money
    delivery_fee: Money
    total: Money

    def to_dict(self) -> dict:
        return {
            "subtotal": self.subtotal.to_dict(),
            "discount": self.discount.to_dict(),
            "tax": self.tax.to_dict(),
            "deliveryFee": self.delivery_fee.to_dict(),
            "total": self.total.to_dict(),
        }


@dataclass
class ValidationResult:
    issues: list[dict] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict:
        return {"valid": self.valid, "issues": self.issues}
