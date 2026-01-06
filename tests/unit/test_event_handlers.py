import pytest
from decimal import Decimal
from uuid import uuid4

from distribution.domain import events, model
from distribution.domain.model import InvoiceStatus
from distribution.service_layer import handlers
from distribution.service_layer.unit_of_work import FakeUnitOfWork


def _delivery_confirmed_event(**kwargs):
    defaults = dict(
        dispatch_id=uuid4(), warehouse_id=uuid4(), product_id=uuid4(),
        customer_id=uuid4(), confirmed_quantity=Decimal("90"),
        unit="litres", unit_price=Decimal("5"), currency="GHS",
        total_amount=Decimal("450.00"), confirmed_by="supervisor",
    )
    defaults.update(kwargs)
    return events.DeliveryConfirmed(**defaults)


# ── record_stock_receipt_entry ────────────────────────────────────────────────

async def test_receipt_entry_written_to_ledger():
    uow = FakeUnitOfWork()
    ev = events.StockReceived(
        warehouse_id=uuid4(), product_id=uuid4(),
        quantity=Decimal("5000"), unit="litres",
        supplier_name="BOST", reference_no="GRN-001",
    )
    await handlers.record_stock_receipt_entry(ev, uow)
    assert len(uow.stock_ledger._entries) == 1
    entry = uow.stock_ledger._entries[0]
    assert entry.entry_type == "receipt"
    assert entry.quantity == Decimal("5000")
    assert entry.unit == "litres"
    assert "BOST" in entry.note
    assert "GRN-001" in entry.note


async def test_receipt_entry_uses_new_reference_id():
    uow = FakeUnitOfWork()
    ev = events.StockReceived(uuid4(), uuid4(), Decimal("100"), "litres", "Sup", "REF-1")
    await handlers.record_stock_receipt_entry(ev, uow)
    assert uow.stock_ledger._entries[0].reference_id is not None


# ── generate_invoice ──────────────────────────────────────────────────────────

async def test_generate_invoice_creates_unpaid_invoice():
    uow = FakeUnitOfWork()
    ev = _delivery_confirmed_event()
    await handlers.generate_invoice(ev, uow)
    assert len(uow.invoices._store) == 1
    inv = list(uow.invoices._store.values())[0]
    assert inv.status == InvoiceStatus.UNPAID
    assert inv.total_amount.amount == Decimal("450.00")
    assert inv.total_amount.currency == "GHS"
    assert str(inv.dispatch_id) == str(ev.dispatch_id)


async def test_generate_invoice_is_idempotent():
    uow = FakeUnitOfWork()
    ev = _delivery_confirmed_event()
    await handlers.generate_invoice(ev, uow)
    await handlers.generate_invoice(ev, uow)
    assert len(uow.invoices._store) == 1


async def test_generate_invoice_links_to_customer():
    uow = FakeUnitOfWork()
    cust_id = uuid4()
    ev = _delivery_confirmed_event(customer_id=cust_id)
    await handlers.generate_invoice(ev, uow)
    inv = list(uow.invoices._store.values())[0]
    assert str(inv.customer_id) == str(cust_id)


# ── record_stock_dispatch_entry ───────────────────────────────────────────────

async def test_dispatch_entry_written_to_ledger():
    uow = FakeUnitOfWork()
    ev = _delivery_confirmed_event(confirmed_quantity=Decimal("85"))
    await handlers.record_stock_dispatch_entry(ev, uow)
    assert len(uow.stock_ledger._entries) == 1
    entry = uow.stock_ledger._entries[0]
    assert entry.entry_type == "dispatch"
    assert entry.quantity == Decimal("85")
    assert entry.unit == "litres"
    assert "supervisor" in entry.note


async def test_dispatch_entry_uses_dispatch_id_as_reference():
    uow = FakeUnitOfWork()
    dispatch_id = uuid4()
    ev = _delivery_confirmed_event(dispatch_id=dispatch_id)
    await handlers.record_stock_dispatch_entry(ev, uow)
    assert str(uow.stock_ledger._entries[0].reference_id) == str(dispatch_id)


async def test_both_delivery_handlers_fire_independently():
    uow = FakeUnitOfWork()
    ev = _delivery_confirmed_event()
    await handlers.generate_invoice(ev, uow)
    await handlers.record_stock_dispatch_entry(ev, uow)
    assert len(uow.invoices._store) == 1
    assert len(uow.stock_ledger._entries) == 1
