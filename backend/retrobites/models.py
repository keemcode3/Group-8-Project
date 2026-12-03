from dataclasses import dataclass, field, replace
from enum import StrEnum


@dataclass(frozen=True)
class Money:
    amount: int
    currency: str

    def __post_init__(self) -> None:
        if isinstance(self.amount, bool) or not isinstance(self.amount, int) or not 0 <= self.amount <= 2147483647:
            raise ValueError("money amount must be a nonnegative integer")
        if self.currency != "USD":
            raise ValueError("money currency must be a non-empty string")

    def to_dict(self) -> dict:
        return {"amount": self.amount, "currency": self.currency}


class OwnerKind(StrEnum):
    CUSTOMER = "customer"
    GUEST = "guest"


@dataclass(frozen=True)
class OwnerRef:
    """Trusted identity reference; never constructed from request body IDs."""

    kind: OwnerKind
    subject: str

    def __post_init__(self) -> None:
        if not self.subject:
            raise ValueError("owner subject is required")


@dataclass(frozen=True)
class AuthContext:
    owner: OwnerRef | None
    roles: frozenset[str] = frozenset()

    @property
    def is_staff(self) -> bool:
        return "staff" in self.roles


@dataclass(frozen=True)
class Customization:
    id: str
    name: str
    price_adjustment: Money
    available: bool = True

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "priceAdjustment": self.price_adjustment.to_dict(), "available": self.available}


@dataclass(frozen=True)
class MenuItem:
    id: str
    name: str
    price: Money
    available: bool = True
    option_ids: frozenset[str] = frozenset()
    customizations: tuple[Customization, ...] = ()
    category_id: str | None = None
    category_name: str | None = None

    def __post_init__(self) -> None:
        if not self.id or not self.name:
            raise ValueError("menu item id and name are required")
        if self.customizations:
            object.__setattr__(self, "option_ids", frozenset(option.id for option in self.customizations if option.available))


@dataclass(frozen=True)
class CartItem:
    id: str
    menu_item_id: str
    quantity: int
    option_ids: tuple[str, ...] = ()
    special_instructions: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or not 1 <= self.quantity <= 99:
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
    owner: OwnerRef
    items: tuple[CartItem, ...] = ()
    revision: int = 0
    checked_out: bool = False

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


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


class OrderStatus(StrEnum):
    PENDING_PAYMENT = "pending"
    CONFIRMED = "confirmed"
    ACCEPTED = "accepted"
    PREPARING = "preparing"
    READY_FOR_PICKUP = "ready_for_pickup"
    PICKED_UP = "picked_up"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class OrderItemSnapshot:
    menu_item_id: str
    name: str
    unit_price: Money
    quantity: int
    option_ids: tuple[str, ...] = ()
    special_instructions: str | None = None
    public_id: str = ""
    customizations: tuple[Customization, ...] = ()

    def to_dict(self) -> dict:
        value = {
            "id": self.public_id,
            "menuItemId": self.menu_item_id,
            "name": self.name,
            "unitPrice": self.unit_price.to_dict(),
            "quantity": self.quantity,
            "optionIds": list(self.option_ids),
            "customizations": [option.to_dict() for option in self.customizations],
        }
        if self.special_instructions is not None:
            value["specialInstructions"] = self.special_instructions
        return value


@dataclass(frozen=True)
class Order:
    id: str
    owner: OwnerRef
    access_token_hash: str
    items: tuple[OrderItemSnapshot, ...]
    totals: Totals
    fulfillment: dict
    customer: dict
    status: OrderStatus = OrderStatus.PENDING_PAYMENT
    payment_status: PaymentStatus = PaymentStatus.PENDING
    payment_reference: str | None = None
    estimated_completion_at: str | None = None
    updated_at: str = ""
    cancellation_reason: str | None = None
    version: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "items": [item.to_dict() for item in self.items],
            "totals": self.totals.to_dict(),
            "fulfillment": self.fulfillment,
            "status": self.status.value,
            "paymentStatus": self.payment_status.value,
            "estimatedCompletionAt": self.estimated_completion_at,
        }


@dataclass(frozen=True)
class PaymentResult:
    status: PaymentStatus
    reference: str


@dataclass(frozen=True)
class CheckoutClaim:
    order: Order
    created: bool
