from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID


@dataclass
class OperatorRegistered:
    operator_id: UUID
    email: str


@dataclass
class StockReceived:
    warehouse_id: UUID
    product_id: UUID
    quantity: Decimal
    unit: str
    supplier_name: str
    reference_no: str


@dataclass
class DispatchCreated:
    dispatch_id: UUID
    warehouse_id: UUID
    product_id: UUID
    customer_id: UUID
    quantity: Decimal
    unit: str


@dataclass
class DispatchInTransit:
    dispatch_id: UUID


@dataclass
class DeliveryConfirmed:
    dispatch_id: UUID
    warehouse_id: UUID
    product_id: UUID
    customer_id: UUID
    confirmed_quantity: Decimal
    unit: str
    unit_price: Decimal
    currency: str
    total_amount: Decimal
    confirmed_by: str


@dataclass
class PaymentReceived:
    invoice_id: UUID
    customer_id: UUID
    amount: Decimal
    payment_reference: str
    outstanding_after: Decimal


@dataclass
class InvoicePaid:
    invoice_id: UUID
    customer_id: UUID
    total_amount: Decimal
    currency: str
