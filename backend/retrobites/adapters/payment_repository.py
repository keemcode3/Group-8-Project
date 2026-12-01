"""Isolated payment persistence test double."""
from threading import RLock

from ..errors import Conflict
from ..models import PaymentResult


class InMemoryPaymentRepository:
    def __init__(self):
        self._attempts: dict[tuple[str, str], PaymentResult | None] = {}
        self._lock = RLock()

    def reserve_attempt(self, order_public_id: str, attempt_key: str) -> bool:
        with self._lock:
            key = (order_public_id, attempt_key)
            if key in self._attempts:
                return False
            self._attempts[key] = None
            return True

    def record_result(self, order_public_id: str, attempt_key: str, result: PaymentResult) -> None:
        with self._lock:
            key = (order_public_id, attempt_key)
            if key not in self._attempts:
                raise Conflict("Payment attempt was not reserved")
            previous = self._attempts[key]
            if previous is not None and previous != result:
                raise Conflict("Payment attempt already has a different result")
            self._attempts[key] = result

    def get_result(self, order_public_id: str, attempt_key: str) -> PaymentResult | None:
        with self._lock:
            return self._attempts.get((order_public_id, attempt_key))
