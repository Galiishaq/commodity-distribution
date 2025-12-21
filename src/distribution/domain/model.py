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


class Warehouse:
    """Does not store stock balances — those are computed from the stock ledger."""

    def __init__(self, id: UUID, name: str, location: str, operator_id: UUID, created_at: datetime):
        self.id = id
        self.name = name
        self.location = location
        self.operator_id = operator_id
        self.created_at = created_at
        self.events: list = []

    @staticmethod
    def create(name: str, location: str, operator_id: UUID) -> Warehouse:
        if not name or not name.strip():
            raise ValueError("Warehouse name cannot be empty")
        wh = Warehouse(id=uuid4(), name=name, location=location,
                       operator_id=operator_id, created_at=datetime.utcnow())
        return wh

    def receive_stock(self, product_id: UUID, quantity: Quantity, supplier_name: str, reference_no: str):
        if not supplier_name or not supplier_name.strip():
            raise ValueError("Supplier name cannot be empty")
        if not reference_no or not reference_no.strip():
            raise ValueError("Reference number cannot be empty")
        self.events.append(events.StockReceived(
            warehouse_id=self.id,
            product_id=product_id,
            quantity=quantity.amount,
            unit=quantity.unit,
            supplier_name=supplier_name,
            reference_no=reference_no,
        ))


class Dispatch:
    """
    Status transitions (one-way): PENDING → IN_TRANSIT → DELIVERED
    Invariants enforced on each transition — see method docstrings.
    """

    def __init__(
        self,
        id: UUID,
        warehouse_id: UUID,
        product_id: UUID,
        customer_id: UUID,
        quantity: Quantity,
        unit_price: Money,
        driver_name: str,
        vehicle_ref: str,
        status: DispatchStatus = DispatchStatus.PENDING,
        created_at: datetime | None = None,
        delivered_at: datetime | None = None,
    ):
        self.id = id
        self.warehouse_id = warehouse_id
        self.product_id = product_id
        self.customer_id = customer_id
        self.quantity = quantity
        self.unit_price = unit_price
        self.driver_name = driver_name
        self.vehicle_ref = vehicle_ref
        self.status = status
        self.created_at = created_at or datetime.utcnow()
        self.delivered_at = delivered_at
        self.events: list = []

    @staticmethod
    def create(
        warehouse_id: UUID,
        product_id: UUID,
        customer_id: UUID,
        quantity: Decimal,
        unit: str,
        unit_price: Decimal,
        currency: str,
        driver_name: str,
        vehicle_ref: str,
    ) -> Dispatch:
        if not driver_name or not driver_name.strip():
            raise ValueError("Driver name cannot be empty")
        if not vehicle_ref or not vehicle_ref.strip():
            raise ValueError("Vehicle reference cannot be empty")
        d = Dispatch(
            id=uuid4(),
            warehouse_id=warehouse_id,
            product_id=product_id,
            customer_id=customer_id,
            quantity=Quantity(quantity, unit),
            unit_price=Money(unit_price, currency),
            driver_name=driver_name,
            vehicle_ref=vehicle_ref,
        )
        d.events.append(events.DispatchCreated(
            dispatch_id=d.id,
            warehouse_id=warehouse_id,
            product_id=product_id,
            customer_id=customer_id,
            quantity=quantity,
            unit=unit,
        ))
        return d

    def mark_in_transit(self):
        if self.status != DispatchStatus.PENDING:
            raise InvalidStatusTransition(
                f"Cannot mark in-transit a dispatch with status {self.status}"
            )
        self.status = DispatchStatus.IN_TRANSIT
        self.events.append(events.DispatchInTransit(dispatch_id=self.id))

    def confirm_delivery(self, confirmed_quantity: Decimal, confirmed_by: str):
        """confirmed_quantity must be > 0 and <= dispatched quantity."""
        if self.status != DispatchStatus.IN_TRANSIT:
            raise InvalidStatusTransition(
                f"Cannot confirm delivery of a dispatch with status {self.status}"
            )
        if confirmed_quantity <= 0:
            raise ValueError("Confirmed quantity must be greater than zero")
        if confirmed_quantity > self.quantity.amount:
            raise ValueError(
                f"Confirmed quantity {confirmed_quantity} exceeds dispatched {self.quantity.amount}"
            )
        self.status = DispatchStatus.DELIVERED
        self.delivered_at = datetime.utcnow()
        total_amount = (confirmed_quantity * self.unit_price.amount).quantize(Decimal("0.01"))
        self.events.append(events.DeliveryConfirmed(
            dispatch_id=self.id,
            warehouse_id=self.warehouse_id,
            product_id=self.product_id,
            customer_id=self.customer_id,
            confirmed_quantity=confirmed_quantity,
            unit=self.quantity.unit,
            unit_price=self.unit_price.amount,
            currency=self.unit_price.currency,
            total_amount=total_amount,
            confirmed_by=confirmed_by,
        ))
