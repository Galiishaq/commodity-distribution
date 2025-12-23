from sqlalchemy import (
    Column, Date, DateTime, Enum as SAEnum, MetaData,
    Numeric, String, Table, UniqueConstraint,
)
from sqlalchemy.orm import registry
from sqlalchemy import event

from distribution.domain import model

mapper_registry = registry()
metadata = mapper_registry.metadata

operators_table = Table("operators", metadata,
    Column("id",              String(36), primary_key=True),
    Column("name",            String(255), nullable=False),
    Column("email",           String(255), unique=True, nullable=False),
    Column("hashed_password", String(255), nullable=False),
    Column("api_key",         String(64), unique=True, nullable=False, index=True),
    Column("created_at",      DateTime, nullable=False),
)

customers_table = Table("customers", metadata,
    Column("id",           String(36), primary_key=True),
    Column("name",         String(255), nullable=False),
    Column("email",        String(255), unique=True, nullable=False),
    Column("phone",        String(50), nullable=False),
    Column("region",       String(255), nullable=False),
    Column("credit_limit", Numeric(18, 2), nullable=False),
    Column("currency",     String(10), nullable=False),
    Column("created_at",   DateTime, nullable=False),
)

products_table = Table("products", metadata,
    Column("id",                  String(36), primary_key=True),
    Column("name",                String(255), nullable=False),
    Column("sku",                 String(100), unique=True, nullable=False, index=True),
    Column("category",            String(100), nullable=False),
    Column("default_unit",        String(50), nullable=False),
    Column("low_stock_threshold", Numeric(18, 3), nullable=False),
    Column("created_at",          DateTime, nullable=False),
)

warehouses_table = Table("warehouses", metadata,
    Column("id",          String(36), primary_key=True),
    Column("name",        String(255), nullable=False),
    Column("location",    String(500), nullable=False),
    Column("operator_id", String(36), nullable=False, index=True),
    Column("created_at",  DateTime, nullable=False),
)

dispatches_table = Table("dispatches", metadata,
    Column("id",           String(36), primary_key=True),
    Column("warehouse_id", String(36), nullable=False, index=True),
    Column("product_id",   String(36), nullable=False, index=True),
    Column("customer_id",  String(36), nullable=False, index=True),
    Column("quantity",     Numeric(18, 3), nullable=False),
    Column("unit",         String(50), nullable=False),
    Column("unit_price",   Numeric(18, 2), nullable=False),
    Column("currency",     String(10), nullable=False),
    Column("driver_name",  String(255), nullable=False),
    Column("vehicle_ref",  String(100), nullable=False),
    Column("status",       SAEnum("pending", "in_transit", "delivered", name="dispatch_status"), nullable=False),
    Column("created_at",   DateTime, nullable=False),
    Column("delivered_at", DateTime, nullable=True),
)

invoices_table = Table("invoices", metadata,
    Column("id",           String(36), primary_key=True),
    Column("dispatch_id",  String(36), unique=True, nullable=False, index=True),
    Column("customer_id",  String(36), nullable=False, index=True),
    Column("total_amount", Numeric(18, 2), nullable=False),
    Column("currency",     String(10), nullable=False),
    Column("amount_paid",  Numeric(18, 2), nullable=False),
    Column("status",       SAEnum("unpaid", "partially_paid", "paid", "overdue", name="invoice_status"), nullable=False),
    Column("due_date",     Date, nullable=False),
    Column("created_at",   DateTime, nullable=False),
)

invoice_payments_table = Table("invoice_payments", metadata,
    Column("id",                String(36), primary_key=True),
    Column("invoice_id",        String(36), nullable=False, index=True),
    Column("amount",            Numeric(18, 2), nullable=False),
    Column("currency",          String(10), nullable=False),
    Column("payment_reference", String(255), nullable=False),
    Column("recorded_at",       DateTime, nullable=False),
    UniqueConstraint("invoice_id", "payment_reference", name="uq_invoice_payment_ref"),
)

stock_ledger_table = Table("stock_ledger", metadata,
    Column("id",           String(36), primary_key=True),
    Column("warehouse_id", String(36), nullable=False, index=True),
    Column("product_id",   String(36), nullable=False, index=True),
    Column("entry_type",   SAEnum("receipt", "dispatch", "adjustment", name="ledger_entry_type"), nullable=False),
    Column("quantity",     Numeric(18, 3), nullable=False),
    Column("unit",         String(50), nullable=False),
    Column("reference_id", String(36), nullable=False),
    Column("note",         String(500), nullable=False),
    Column("created_at",   DateTime, nullable=False),
)


def start_mappers():
    if mapper_registry.mappers:
        return
    mapper_registry.map_imperatively(model.Operator, operators_table)
    mapper_registry.map_imperatively(model.Customer, customers_table)
    mapper_registry.map_imperatively(model.Product, products_table)
    mapper_registry.map_imperatively(model.Warehouse, warehouses_table)
    mapper_registry.map_imperatively(model.Dispatch, dispatches_table)
    mapper_registry.map_imperatively(model.Invoice, invoices_table)
    mapper_registry.map_imperatively(model.InvoicePayment, invoice_payments_table)
    mapper_registry.map_imperatively(model.StockLedgerEntry, stock_ledger_table)

    for cls in (model.Operator, model.Customer, model.Product,
                model.Warehouse, model.Dispatch, model.Invoice):
        @event.listens_for(cls, "load")
        def _reset_events(instance, _):
            instance.events = []
