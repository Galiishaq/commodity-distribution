import pytest
from decimal import Decimal
from uuid import uuid4

from distribution.domain.model import (
    Quantity,
    Money,
    Dispatch,
    DispatchStatus,
    Invoice,
    InvoiceStatus,
    StockLedgerEntry,
    InvalidStatusTransition,
    OverpaymentError,
    Customer,
    Product,
)
from distribution.domain import events


# ── Quantity ─────────────────────────────────────────────────────────────────


def test_quantity_rejects_zero():
    with pytest.raises(ValueError):
        Quantity(Decimal("0"), "litres")


def test_quantity_rejects_negative():
    with pytest.raises(ValueError):
        Quantity(Decimal("-5"), "kg")


def test_quantity_rejects_unsupported_unit():
    with pytest.raises(ValueError):
        Quantity(Decimal("10"), "barrels")


def test_quantity_add_same_unit():
    a = Quantity(Decimal("100"), "litres")
    b = Quantity(Decimal("50"), "litres")
    assert (a + b) == Quantity(Decimal("150"), "litres")


def test_quantity_add_raises_on_unit_mismatch():
    with pytest.raises(ValueError):
        Quantity(Decimal("100"), "litres") + Quantity(Decimal("50"), "kg")


def test_quantity_ge():
    assert Quantity(Decimal("100"), "litres") >= Quantity(Decimal("50"), "litres")
    assert not (Quantity(Decimal("50"), "litres") >= Quantity(Decimal("100"), "litres"))


def test_quantity_ge_raises_on_unit_mismatch():
    with pytest.raises(ValueError):
        Quantity(Decimal("100"), "litres") >= Quantity(Decimal("50"), "kg")


# ── Money ─────────────────────────────────────────────────────────────────────


def test_money_rejects_zero():
    with pytest.raises(ValueError):
        Money(Decimal("0"), "GHS")


def test_money_rejects_unsupported_currency():
    with pytest.raises(ValueError):
        Money(Decimal("100"), "BTC")


def test_money_add_same_currency():
    assert Money(Decimal("100"), "GHS") + Money(Decimal("50"), "GHS") == Money(Decimal("150"), "GHS")


def test_money_add_raises_on_currency_mismatch():
    with pytest.raises(ValueError):
        Money(Decimal("100"), "GHS") + Money(Decimal("50"), "USD")


# ── Customer ──────────────────────────────────────────────────────────────────


def test_customer_zero_credit_limit_is_valid():
    c = Customer.register("Depot", "d@co.com", "0244", "Accra", Decimal("0"), "GHS")
    assert c.credit_limit == Decimal("0")


def test_customer_negative_credit_limit_raises():
    with pytest.raises(ValueError):
        Customer.register("X", "x@co.com", "0", "Accra", Decimal("-1"), "GHS")


def test_customer_unsupported_currency_raises():
    with pytest.raises(ValueError):
        Customer.register("X", "x@co.com", "0", "Accra", Decimal("100"), "XYZ")


# ── Product ───────────────────────────────────────────────────────────────────


def test_product_rejects_unsupported_unit():
    with pytest.raises(ValueError):
        Product.create("Diesel", "DSL-001", "fuel", "barrels", Decimal("500"))


def test_product_rejects_zero_threshold():
    with pytest.raises(ValueError):
        Product.create("Diesel", "DSL-001", "fuel", "litres", Decimal("0"))


# ── Dispatch ──────────────────────────────────────────────────────────────────


def _make_dispatch(**kwargs):
    defaults = dict(
        warehouse_id=uuid4(), product_id=uuid4(), customer_id=uuid4(),
        quantity=Decimal("100"), unit="litres",
        unit_price=Decimal("5"), currency="GHS",
        driver_name="Kofi", vehicle_ref="GH-123",
    )
    defaults.update(kwargs)
    return Dispatch.create(**defaults)


def test_dispatch_create_rejects_empty_driver_name():
    with pytest.raises(ValueError, match="Driver name"):
        _make_dispatch(driver_name="")


def test_dispatch_create_rejects_empty_vehicle_ref():
    with pytest.raises(ValueError, match="Vehicle reference"):
        _make_dispatch(vehicle_ref="  ")


def test_dispatch_starts_pending():
    assert _make_dispatch().status == DispatchStatus.PENDING


def test_dispatch_cannot_confirm_from_pending():
    d = _make_dispatch()
    with pytest.raises(InvalidStatusTransition):
        d.confirm_delivery(Decimal("100"), "supervisor")


def test_dispatch_mark_in_transit():
    d = _make_dispatch()
    d.mark_in_transit()
    assert d.status == DispatchStatus.IN_TRANSIT


def test_dispatch_cannot_mark_in_transit_twice():
    d = _make_dispatch()
    d.mark_in_transit()
    with pytest.raises(InvalidStatusTransition):
        d.mark_in_transit()


def test_dispatch_confirm_raises_delivery_confirmed_event():
    d = _make_dispatch()
    d.mark_in_transit()
    d.confirm_delivery(Decimal("90"), "supervisor")
    assert d.status == DispatchStatus.DELIVERED
    assert isinstance(d.events[-1], events.DeliveryConfirmed)


def test_dispatch_confirmed_quantity_cannot_exceed_dispatched():
    d = _make_dispatch()
    d.mark_in_transit()
    with pytest.raises(ValueError, match="exceeds dispatched"):
        d.confirm_delivery(Decimal("101"), "supervisor")


def test_dispatch_confirmed_quantity_cannot_be_zero():
    d = _make_dispatch()
    d.mark_in_transit()
    with pytest.raises(ValueError):
        d.confirm_delivery(Decimal("0"), "supervisor")


def test_dispatch_total_amount_calculated_correctly():
    d = _make_dispatch(quantity=Decimal("100"), unit_price=Decimal("12.50"))
    d.mark_in_transit()
    d.confirm_delivery(Decimal("90"), "supervisor")
    ev = d.events[-1]
    assert ev.total_amount == Decimal("1125.00")


# ── Invoice ───────────────────────────────────────────────────────────────────


def test_invoice_starts_unpaid():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("1000"), "GHS")
    assert inv.status == InvoiceStatus.UNPAID
    assert inv.outstanding_balance == Decimal("1000")


def test_invoice_partial_payment_updates_status():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("1000"), "GHS")
    inv.record_payment(Decimal("400"), "REF-001")
    assert inv.status == InvoiceStatus.PARTIALLY_PAID
    assert inv.outstanding_balance == Decimal("600")


def test_invoice_full_payment_marks_paid_and_raises_event():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("500"), "GHS")
    inv.record_payment(Decimal("500"), "REF-002")
    assert inv.status == InvoiceStatus.PAID
    assert any(isinstance(e, events.InvoicePaid) for e in inv.events)


def test_invoice_overpayment_raises():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("200"), "GHS")
    with pytest.raises(OverpaymentError):
        inv.record_payment(Decimal("201"), "REF-003")


def test_invoice_payment_rejects_empty_reference():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("100"), "GHS")
    with pytest.raises(ValueError, match="reference"):
        inv.record_payment(Decimal("50"), "")


def test_invoice_payment_rejects_zero_amount():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("100"), "GHS")
    with pytest.raises(ValueError):
        inv.record_payment(Decimal("0"), "REF-001")


def test_invoice_mark_overdue():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("100"), "GHS")
    inv.mark_overdue()
    assert inv.status == InvoiceStatus.OVERDUE


def test_invoice_paid_cannot_be_marked_overdue():
    inv = Invoice.generate(uuid4(), uuid4(), Decimal("100"), "GHS")
    inv.record_payment(Decimal("100"), "REF-001")
    inv.mark_overdue()
    assert inv.status == InvoiceStatus.PAID  # overdue doesn't override paid


# ── StockLedgerEntry ──────────────────────────────────────────────────────────


def test_stock_ledger_entry_rejects_zero_quantity():
    with pytest.raises(ValueError):
        StockLedgerEntry.receipt(uuid4(), uuid4(), Decimal("0"), "litres", uuid4(), "note")


def test_stock_ledger_entry_rejects_invalid_entry_type():
    with pytest.raises(ValueError, match="entry_type"):
        StockLedgerEntry._validate("purchase", Decimal("100"))


def test_stock_ledger_receipt_entry():
    e = StockLedgerEntry.receipt(uuid4(), uuid4(), Decimal("5000"), "litres", uuid4(), "delivery note")
    assert e.entry_type == "receipt"
    assert e.quantity == Decimal("5000")


def test_stock_ledger_dispatch_entry():
    e = StockLedgerEntry.dispatch(uuid4(), uuid4(), Decimal("200"), "litres", uuid4(), "dispatch note")
    assert e.entry_type == "dispatch"
