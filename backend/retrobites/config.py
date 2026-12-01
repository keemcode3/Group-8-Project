from dataclasses import dataclass


@dataclass(frozen=True)
class PricingConfig:
    """Owner-supplied pricing policy, expressed entirely in integer minor units."""

    currency: str = "USD"
    tax_rate_basis_points: int = 0
    delivery_fee: int = 0
    discount_amount: int = 0

    def __post_init__(self) -> None:
        if not self.currency.strip():
            raise ValueError("currency must not be empty")
        if not 0 <= self.tax_rate_basis_points <= 10_000:
            raise ValueError("tax_rate_basis_points must be between 0 and 10000")
        if self.delivery_fee < 0 or self.discount_amount < 0:
            raise ValueError("fees and discounts cannot be negative")
