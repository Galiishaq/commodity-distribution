from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID


@dataclass
class RegisterOperator:
    name: str
    email: str
    password: str
    role: str = "staff"


@dataclass
class CreateApiKey:
    name: str
    created_by_id: UUID


@dataclass
class RevokeApiKey:
    api_key_id: UUID


@dataclass
class AuthenticateOperator:
    email: str
    password: str


@dataclass
class RegisterCustomer:
    name: str
    email: str
    phone: str
    region: str
    credit_limit: Decimal
    currency: str = "GHS"


@dataclass
class CreateProduct:
    name: str
    sku: str
    category: str
    default_unit: str
    low_stock_threshold: Decimal


@dataclass
class CreateWarehouse:
    name: str
    location: str
    operator_id: UUID


@dataclass
class ReceiveStock:
    warehouse_id: UUID
    product_id: UUID
    quantity: Decimal
    unit: str
    supplier_name: str
    reference_no: str


@dataclass
class CreateDispatch:
    warehouse_id: UUID
    product_id: UUID
    customer_id: UUID
    quantity: Decimal
    unit: str
    unit_price: Decimal
    currency: str
    driver_name: str
    vehicle_ref: str


@dataclass
class MarkInTransit:
    dispatch_id: UUID


@dataclass
class ConfirmDelivery:
    dispatch_id: UUID
    confirmed_quantity: Decimal
    confirmed_by: str


@dataclass
class RecordPayment:
    invoice_id: UUID
    amount: Decimal
    payment_reference: str
