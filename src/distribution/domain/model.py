from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

SUPPORTED_UNITS = {"litres", "kg", "tonnes", "cylinders", "bags", "units"}
SUPPORTED_CURRENCIES = {"GHS", "USD", "NGN", "EUR"}


@dataclass(frozen=True)
class Quantity:
    amount: Decimal
    unit: str

    def __post_init__(self):
        if self.amount <= 0:
            raise ValueError(f"Quantity must be greater than zero, got {self.amount}")
        if self.unit not in SUPPORTED_UNITS:
            raise ValueError(f"Unsupported unit: {self.unit}")

    def __add__(self, other: Quantity) -> Quantity:
        if self.unit != other.unit:
            raise ValueError(f"Cannot add {self.unit} and {other.unit}")
        return Quantity(self.amount + other.amount, self.unit)

    def __sub__(self, other: Quantity) -> Quantity:
        if self.unit != other.unit:
            raise ValueError(f"Cannot subtract {other.unit} from {self.unit}")
        return Quantity(self.amount - other.amount, self.unit)

    def __ge__(self, other: Quantity) -> bool:
        if self.unit != other.unit:
            raise ValueError(f"Cannot compare {self.unit} and {other.unit}")
        return self.amount >= other.amount


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str = "GHS"

    def __post_init__(self):
        if self.amount <= 0:
            raise ValueError(f"Money amount must be greater than zero, got {self.amount}")
        if self.currency not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency: {self.currency}")

    def __add__(self, other: Money) -> Money:
        if self.currency != other.currency:
            raise ValueError(f"Cannot add {self.currency} and {other.currency}")
        return Money(self.amount + other.amount, self.currency)

    def __ge__(self, other: Money) -> bool:
        if self.currency != other.currency:
            raise ValueError(f"Cannot compare {self.currency} and {other.currency}")
        return self.amount >= other.amount


class DispatchStatus(str, Enum):
    PENDING = "pending"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"


class InvoiceStatus(str, Enum):
    UNPAID = "unpaid"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    OVERDUE = "overdue"


class InvalidStatusTransition(Exception):
    pass


class OverpaymentError(Exception):
    pass
