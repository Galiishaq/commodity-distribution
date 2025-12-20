from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

from distribution.domain import events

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


class Operator:
    def __init__(
        self,
        id: UUID,
        name: str,
        email: str,
        hashed_password: str,
        api_key: str,
        created_at: datetime,
    ):
        self.id = id
        self.name = name
        self.email = email
        self.hashed_password = hashed_password
        self.api_key = api_key
        self.created_at = created_at
        self.events: list = []

    @staticmethod
    def register(name: str, email: str, raw_password: str, hasher, key_generator) -> Operator:
        op = Operator(
            id=uuid4(),
            name=name,
            email=email,
            hashed_password=hasher.hash(raw_password),
            api_key=key_generator.generate(),
            created_at=datetime.utcnow(),
        )
        op.events.append(events.OperatorRegistered(operator_id=op.id, email=email))
        return op

    def verify_password(self, raw_password: str, hasher) -> bool:
        return hasher.verify(raw_password, self.hashed_password)


class Customer:
    """
    Invariants:
      - credit_limit must be >= 0 — zero means no credit extended
      - currency must be one of the supported codes
    """

    def __init__(
        self,
        id: UUID,
        name: str,
        email: str,
        phone: str,
        region: str,
        credit_limit: Decimal,
        currency: str,
        created_at: datetime,
    ):
        self.id = id
        self.name = name
        self.email = email
        self.phone = phone
        self.region = region
        self.credit_limit = credit_limit
        self.currency = currency
        self.created_at = created_at
        self.events: list = []

    @staticmethod
    def register(
        name: str, email: str, phone: str, region: str,
        credit_limit: Decimal, currency: str,
    ) -> Customer:
        if credit_limit < 0:
            raise ValueError("Credit limit cannot be negative")
        if currency not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency: {currency}")
        return Customer(
            id=uuid4(),
            name=name,
            email=email,
            phone=phone,
            region=region,
            credit_limit=credit_limit,
            currency=currency,
            created_at=datetime.utcnow(),
        )


class Product:
    """
    Invariants:
      - sku must be unique (enforced by DB + handler)
      - default_unit must be in SUPPORTED_UNITS
      - low_stock_threshold must be > 0
    """

    def __init__(
        self,
        id: UUID,
        name: str,
        sku: str,
        category: str,
        default_unit: str,
        low_stock_threshold: Decimal,
        created_at: datetime,
    ):
        self.id = id
        self.name = name
        self.sku = sku
        self.category = category
        self.default_unit = default_unit
        self.low_stock_threshold = low_stock_threshold
        self.created_at = created_at
        self.events: list = []

    @staticmethod
    def create(
        name: str, sku: str, category: str, default_unit: str, low_stock_threshold: Decimal,
    ) -> Product:
        if default_unit not in SUPPORTED_UNITS:
            raise ValueError(f"Unsupported unit: {default_unit}")
        if low_stock_threshold <= 0:
            raise ValueError("Low stock threshold must be greater than zero")
        return Product(
            id=uuid4(),
            name=name,
            sku=sku,
            category=category,
            default_unit=default_unit,
            low_stock_threshold=low_stock_threshold,
            created_at=datetime.utcnow(),
        )
