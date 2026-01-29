import uuid as _uuid

from sqlalchemy import (
    Column, Date, DateTime, Enum as SAEnum, MetaData,
    Numeric, String, Table, UniqueConstraint,
)
from sqlalchemy.orm import registry, composite
from sqlalchemy import event
from sqlalchemy.types import TypeDecorator

from distribution.domain import model


class UUIDAsString(TypeDecorator):
    """Stores UUID as a 36-char string; works with both PostgreSQL and SQLite."""
    impl = String(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return _uuid.UUID(value)

mapper_registry = registry()
metadata = mapper_registry.metadata

operators_table = Table("operators", metadata,
    Column("id",              UUIDAsString(), primary_key=True),
    Column("name",            String(255), nullable=False),
    Column("email",           String(255), unique=True, nullable=False),
    Column("hashed_password", String(255), nullable=False),
    Column("role",            String(20), nullable=False, server_default="staff"),
    Column("created_at",      DateTime(timezone=True), nullable=False),
)

api_keys_table = Table("api_keys", metadata,
    Column("id",             UUIDAsString(), primary_key=True),
    Column("name",           String(255), nullable=False),
    Column("key_hash",       String(64), unique=True, nullable=False, index=True),
    Column("prefix",         String(8), nullable=False),
    Column("created_by_id",  UUIDAsString(), nullable=False, index=True),
    Column("created_at",     DateTime(timezone=True), nullable=False),
    Column("revoked_at",     DateTime(timezone=True), nullable=True),
)

customers_table = Table("customers", metadata,
    Column("id",           UUIDAsString(), primary_key=True),
    Column("name",         String(255), nullable=False),
    Column("email",        String(255), unique=True, nullable=False),
    Column("phone",        String(50), nullable=False),
    Column("region",       String(255), nullable=False),
    Column("credit_limit", Numeric(18, 2), nullable=False),
    Column("currency",     String(10), nullable=False),
    Column("created_at",   DateTime(timezone=True), nullable=False),
)

products_table = Table("products", metadata,
    Column("id",                  UUIDAsString(), primary_key=True),
    Column("name",                String(255), nullable=False),
    Column("sku",                 String(100), unique=True, nullable=False, index=True),
    Column("category",            String(100), nullable=False),
    Column("default_unit",        String(50), nullable=False),
    Column("low_stock_threshold", Numeric(18, 3), nullable=False),
    Column("created_at",          DateTime(timezone=True), nullable=False),
)

warehouses_table = Table("warehouses", metadata,
    Column("id",          UUIDAsString(), primary_key=True),
    Column("name",        String(255), nullable=False),
    Column("location",    String(500), nullable=False),
    Column("operator_id", UUIDAsString(), nullable=False, index=True),
    Column("created_at",  DateTime(timezone=True), nullable=False),
)

dispatches_table = Table("dispatches", metadata,
    Column("id",           UUIDAsString(), primary_key=True),
    Column("warehouse_id", UUIDAsString(), nullable=False, index=True),
    Column("product_id",   UUIDAsString(), nullable=False, index=True),
    Column("customer_id",  UUIDAsString(), nullable=False, index=True),
    Column("quantity",     Numeric(18, 3), nullable=False),
    Column("unit",         String(50), nullable=False),
    Column("unit_price",   Numeric(18, 2), nullable=False),
    Column("currency",     String(10), nullable=False),
    Column("driver_name",  String(255), nullable=False),
    Column("vehicle_ref",  String(100), nullable=False),
    Column("status",       SAEnum("pending", "in_transit", "delivered", name="dispatch_status"), nullable=False),
    Column("created_at",   DateTime(timezone=True), nullable=False),
    Column("delivered_at", DateTime(timezone=True), nullable=True),
)

invoices_table = Table("invoices", metadata,
    Column("id",           UUIDAsString(), primary_key=True),
    Column("dispatch_id",  UUIDAsString(), unique=True, nullable=False, index=True),
    Column("customer_id",  UUIDAsString(), nullable=False, index=True),
    Column("total_amount", Numeric(18, 2), nullable=False),
    Column("currency",     String(10), nullable=False),
    Column("amount_paid",  Numeric(18, 2), nullable=False),
    Column("status",       SAEnum("unpaid", "partially_paid", "paid", "overdue", name="invoice_status"), nullable=False),
    Column("due_date",     Date, nullable=False),
    Column("created_at",   DateTime(timezone=True), nullable=False),
)

invoice_payments_table = Table("invoice_payments", metadata,
    Column("id",                UUIDAsString(), primary_key=True),
    Column("invoice_id",        UUIDAsString(), nullable=False, index=True),
    Column("amount",            Numeric(18, 2), nullable=False),
    Column("currency",          String(10), nullable=False),
    Column("payment_reference", String(255), nullable=False),
    Column("recorded_at",       DateTime(timezone=True), nullable=False),
    UniqueConstraint("invoice_id", "payment_reference", name="uq_invoice_payment_ref"),
)

stock_ledger_table = Table("stock_ledger", metadata,
    Column("id",           UUIDAsString(), primary_key=True),
    Column("warehouse_id", UUIDAsString(), nullable=False, index=True),
    Column("product_id",   UUIDAsString(), nullable=False, index=True),
    Column("entry_type",   SAEnum("receipt", "dispatch", "adjustment", name="ledger_entry_type"), nullable=False),
    Column("quantity",     Numeric(18, 3), nullable=False),
    Column("unit",         String(50), nullable=False),
    Column("reference_id", UUIDAsString(), nullable=False),
    Column("note",         String(500), nullable=False),
    Column("created_at",   DateTime(timezone=True), nullable=False),
)


def start_mappers():
    if mapper_registry.mappers:
        return
    mapper_registry.map_imperatively(model.Operator, operators_table)
    mapper_registry.map_imperatively(model.Customer, customers_table)
    mapper_registry.map_imperatively(model.Product, products_table)
    mapper_registry.map_imperatively(model.Warehouse, warehouses_table)
    mapper_registry.map_imperatively(model.Dispatch, dispatches_table, properties={
        # Alias raw columns so SA doesn't auto-create properties with the same
        # names as the composites below, which would trigger a naming conflict.
        "_quantity_val": dispatches_table.c.quantity,
        "_unit_val": dispatches_table.c.unit,
        "_unit_price_val": dispatches_table.c.unit_price,
        "_currency_val": dispatches_table.c.currency,
        "quantity": composite(model.Quantity, dispatches_table.c.quantity, dispatches_table.c.unit),
        "unit_price": composite(model.Money, dispatches_table.c.unit_price, dispatches_table.c.currency),
    })
    mapper_registry.map_imperatively(model.Invoice, invoices_table, properties={
        "_total_amount_val": invoices_table.c.total_amount,
        "_invoice_currency": invoices_table.c.currency,
        "total_amount": composite(model.Money, invoices_table.c.total_amount, invoices_table.c.currency),
    })
    mapper_registry.map_imperatively(model.InvoicePayment, invoice_payments_table)
    mapper_registry.map_imperatively(model.StockLedgerEntry, stock_ledger_table)
    mapper_registry.map_imperatively(model.ApiKey, api_keys_table)

    for cls in (model.Operator, model.Customer, model.Product,
                model.Warehouse, model.Dispatch, model.Invoice):
        @event.listens_for(cls, "load")
        def _reset_events(instance, _):
            instance.events = []
