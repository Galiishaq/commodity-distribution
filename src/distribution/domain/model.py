from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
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

    def __composite_values__(self):
        return self.amount, self.unit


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

    def __composite_values__(self):
        return self.amount, self.currency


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
        role: str,
        created_at: datetime,
    ):
        self.id = id
        self.name = name
        self.email = email
        self.hashed_password = hashed_password
        self.role = role
        self.created_at = created_at
        self.events: list = []

    @staticmethod
    def register(name: str, email: str, raw_password: str, hasher, role: str = "staff") -> Operator:
        op = Operator(
            id=uuid4(),
            name=name,
            email=email,
            hashed_password=hasher.hash(raw_password),
            role=role,
            created_at=datetime.now(timezone.utc),
        )
        op.events.append(events.OperatorRegistered(operator_id=op.id, email=email))
        return op

    def verify_password(self, raw_password: str, hasher) -> bool:
        return hasher.verify(raw_password, self.hashed_password)


class ApiKey:
    """Admin-issued named credential for machine/integration access."""

    def __init__(
        self,
        id: UUID,
        name: str,
        key_hash: str,
        prefix: str,
        created_by_id: UUID,
        created_at: datetime,
        revoked_at: datetime | None = None,
    ):
        self.id = id
        self.name = name
        self.key_hash = key_hash
        self.prefix = prefix
        self.created_by_id = created_by_id
        self.created_at = created_at
        self.revoked_at = revoked_at

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    @staticmethod
    def create(name: str, created_by_id: UUID, raw_key: str) -> ApiKey:
        return ApiKey(
            id=uuid4(),
            name=name,
            key_hash=hashlib.sha256(raw_key.encode()).hexdigest(),
            prefix=raw_key[:8],
            created_by_id=created_by_id,
            created_at=datetime.now(timezone.utc),
        )

    def revoke(self) -> None:
        if self.revoked_at is not None:
            raise ValueError("API key already revoked")
        self.revoked_at = datetime.now(timezone.utc)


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
            created_at=datetime.now(timezone.utc),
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
            created_at=datetime.now(timezone.utc),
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
                       operator_id=operator_id, created_at=datetime.now(timezone.utc))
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
        self.created_at = created_at or datetime.now(timezone.utc)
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
        self.delivered_at = datetime.now(timezone.utc)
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


class Invoice:
    """
    Created by the DeliveryConfirmed event handler — never created by a command directly.

    Invariants:
      - amount_paid is always >= 0 and <= total_amount
      - a payment exceeding outstanding balance raises OverpaymentError
      - OVERDUE is set externally and does not block payments
    """

    def __init__(
        self,
        id: UUID,
        dispatch_id: UUID,
        customer_id: UUID,
        total_amount: Money,
        amount_paid: Decimal,
        status: InvoiceStatus,
        due_date: "date",
        created_at: datetime,
    ):
        self.id = id
        self.dispatch_id = dispatch_id
        self.customer_id = customer_id
        self.total_amount = total_amount
        self.amount_paid = amount_paid
        self.status = status
        self.due_date = due_date
        self.created_at = created_at
        self.events: list = []

    @staticmethod
    def generate(
        dispatch_id: UUID,
        customer_id: UUID,
        total_amount: Decimal,
        currency: str,
        due_days: int = 30,
    ) -> Invoice:
        return Invoice(
            id=uuid4(),
            dispatch_id=dispatch_id,
            customer_id=customer_id,
            total_amount=Money(total_amount, currency),
            amount_paid=Decimal("0"),
            status=InvoiceStatus.UNPAID,
            due_date=date.today() + timedelta(days=due_days),
            created_at=datetime.now(timezone.utc),
        )

    @property
    def outstanding_balance(self) -> Decimal:
        return self.total_amount.amount - self.amount_paid

    def record_payment(self, amount: Decimal, payment_reference: str):
        if amount <= 0:
            raise ValueError("Payment amount must be greater than zero")
        if amount > self.outstanding_balance:
            raise OverpaymentError(
                f"Payment {amount} exceeds outstanding balance {self.outstanding_balance}"
            )
        if not payment_reference or not payment_reference.strip():
            raise ValueError("Payment reference cannot be empty")

        self.amount_paid += amount
        if self.amount_paid >= self.total_amount.amount:
            self.status = InvoiceStatus.PAID
            self.events.append(events.InvoicePaid(
                invoice_id=self.id,
                customer_id=self.customer_id,
                total_amount=self.total_amount.amount,
                currency=self.total_amount.currency,
            ))
        else:
            self.status = InvoiceStatus.PARTIALLY_PAID

        self.events.append(events.PaymentReceived(
            invoice_id=self.id,
            customer_id=self.customer_id,
            amount=amount,
            payment_reference=payment_reference,
            outstanding_after=self.outstanding_balance,
        ))

    def mark_overdue(self):
        if self.status in (InvoiceStatus.UNPAID, InvoiceStatus.PARTIALLY_PAID):
            self.status = InvoiceStatus.OVERDUE


VALID_ENTRY_TYPES = {"receipt", "dispatch", "adjustment"}


@dataclass
class StockLedgerEntry:
    """
    Not an aggregate — no events list.
    Created by event handlers, never directly by command handlers.
    quantity is always positive; sign is determined by entry_type.
    """
    id: UUID
    warehouse_id: UUID
    product_id: UUID
    entry_type: str
    quantity: Decimal
    unit: str
    reference_id: UUID
    note: str
    created_at: datetime

    @staticmethod
    def _validate(entry_type: str, quantity: Decimal):
        if entry_type not in VALID_ENTRY_TYPES:
            raise ValueError(f"Invalid entry_type: {entry_type}")
        if quantity <= 0:
            raise ValueError(f"StockLedgerEntry quantity must be > 0, got {quantity}")

    @staticmethod
    def receipt(warehouse_id, product_id, quantity, unit, reference_id, note) -> StockLedgerEntry:
        StockLedgerEntry._validate("receipt", quantity)
        return StockLedgerEntry(
            id=uuid4(), warehouse_id=warehouse_id, product_id=product_id,
            entry_type="receipt", quantity=quantity, unit=unit,
            reference_id=reference_id, note=note, created_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def dispatch(warehouse_id, product_id, quantity, unit, reference_id, note) -> StockLedgerEntry:
        StockLedgerEntry._validate("dispatch", quantity)
        return StockLedgerEntry(
            id=uuid4(), warehouse_id=warehouse_id, product_id=product_id,
            entry_type="dispatch", quantity=quantity, unit=unit,
            reference_id=reference_id, note=note, created_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def adjustment(warehouse_id, product_id, quantity, unit, reference_id, note) -> StockLedgerEntry:
        StockLedgerEntry._validate("adjustment", quantity)
        return StockLedgerEntry(
            id=uuid4(), warehouse_id=warehouse_id, product_id=product_id,
            entry_type="adjustment", quantity=quantity, unit=unit,
            reference_id=reference_id, note=note, created_at=datetime.now(timezone.utc),
        )


@dataclass
class InvoicePayment:
    """Records a single payment against an Invoice. Not an aggregate."""
    id: UUID
    invoice_id: UUID
    amount: Decimal
    currency: str
    payment_reference: str
    recorded_at: datetime
