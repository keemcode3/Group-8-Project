from datetime import UTC, datetime, timedelta

from ..config import OperationsConfig, PricingConfig
from ..models import Money, ValidationResult


class FulfillmentService:
    def __init__(self, pricing: PricingConfig, operations: OperationsConfig):
        self.pricing = pricing
        self.operations = operations

    def validate(self, fulfillment: object) -> ValidationResult:
        issues: list[dict] = []
        if not isinstance(fulfillment, dict) or fulfillment.get("type") not in {"pickup", "delivery"}:
            issues.append({"code": "INVALID_FULFILLMENT", "message": "fulfillment type must be pickup or delivery"})
        elif fulfillment["type"] == "delivery":
            address = fulfillment.get("address")
            required = ("line1", "city", "region", "postalCode", "country")
            if not isinstance(address, dict) or any(not isinstance(address.get(field), str) or not address[field].strip() for field in required):
                issues.append({"code": "INVALID_DELIVERY_ADDRESS", "message": "Delivery address is incomplete"})
            elif address["country"] != "US":
                issues.append({"code": "INVALID_DELIVERY_COUNTRY", "message": "Delivery country must be US"})
        return ValidationResult(issues)

    def fee(self, fulfillment: dict) -> Money:
        amount = self.pricing.delivery_fee if fulfillment["type"] == "delivery" else 0
        return Money(amount, self.pricing.currency)

    def estimated_completion_at(self, fulfillment: dict) -> str:
        minutes = self.operations.delivery_estimate_minutes if fulfillment["type"] == "delivery" else self.operations.pickup_estimate_minutes
        return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")
