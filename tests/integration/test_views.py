import pytest
from decimal import Decimal
from uuid import uuid4

from distribution.adapters import views
from distribution.domain import model


async def _seed_stock(uow, warehouse_id, product_id, quantity, unit="litres"):
    """Write stock_ledger entries directly via the repo."""
    from distribution.domain.model import StockLedgerEntry
    async with uow:
        entry = StockLedgerEntry.receipt(warehouse_id, product_id, quantity, unit, uuid4(), "test receipt")
        await uow.stock_ledger.add(entry)
        await uow.commit()


# ── stock_levels ──────────────────────────────────────────────────────────────

async def test_stock_levels_returns_running_balance(sqlite_uow, sqlite_session_factory):
    wh_id = uuid4()
    prod_id = uuid4()
    await _seed_stock(sqlite_uow, wh_id, prod_id, Decimal("5000"))
    await _seed_stock(sqlite_uow, wh_id, prod_id, Decimal("2000"))

    async with sqlite_session_factory() as session:
        result = await views.stock_levels(session, wh_id)

    assert len(result) == 1
    assert result[0]["product_id"] == str(prod_id)
    assert result[0]["balance"] == pytest.approx(7000.0)


async def test_stock_levels_only_returns_matching_warehouse(sqlite_uow, sqlite_session_factory):
    wh_id = uuid4()
    other_wh_id = uuid4()
    prod_id = uuid4()
    await _seed_stock(sqlite_uow, wh_id, prod_id, Decimal("1000"))
    await _seed_stock(sqlite_uow, other_wh_id, prod_id, Decimal("500"))

    async with sqlite_session_factory() as session:
        result = await views.stock_levels(session, wh_id)

    assert len(result) == 1
    assert result[0]["balance"] == pytest.approx(1000.0)


async def test_stock_levels_dispatch_reduces_balance(sqlite_uow, sqlite_session_factory):
    wh_id = uuid4()
    prod_id = uuid4()
    from distribution.domain.model import StockLedgerEntry
    async with sqlite_uow:
        await sqlite_uow.stock_ledger.add(StockLedgerEntry.receipt(wh_id, prod_id, Decimal("1000"), "litres", uuid4(), "in"))
        await sqlite_uow.stock_ledger.add(StockLedgerEntry.dispatch(wh_id, prod_id, Decimal("300"), "litres", uuid4(), "out"))
        await sqlite_uow.commit()

    async with sqlite_session_factory() as session:
        result = await views.stock_levels(session, wh_id)

    assert result[0]["balance"] == pytest.approx(700.0)


# ── aged_receivables ──────────────────────────────────────────────────────────

async def test_aged_receivables_includes_unpaid_invoices(sqlite_uow, sqlite_session_factory):
    inv = model.Invoice.generate(uuid4(), uuid4(), Decimal("1000"), "GHS")
    async with sqlite_uow:
        await sqlite_uow.invoices.add(inv)
        await sqlite_uow.commit()

    async with sqlite_session_factory() as session:
        result = await views.aged_receivables(session)

    invoice_ids = [str(r["id"]) for r in result]
    assert str(inv.id) in invoice_ids


async def test_aged_receivables_excludes_paid_invoices(sqlite_uow, sqlite_session_factory):
    inv = model.Invoice.generate(uuid4(), uuid4(), Decimal("500"), "GHS")
    inv.record_payment(Decimal("500"), "PAY-FULL")
    async with sqlite_uow:
        await sqlite_uow.invoices.add(inv)
        await sqlite_uow.commit()

    async with sqlite_session_factory() as session:
        result = await views.aged_receivables(session)

    invoice_ids = [str(r["id"]) for r in result]
    assert str(inv.id) not in invoice_ids


async def test_aged_receivables_buckets_current_invoice(sqlite_uow, sqlite_session_factory):
    inv = model.Invoice.generate(uuid4(), uuid4(), Decimal("800"), "GHS", due_days=30)
    async with sqlite_uow:
        await sqlite_uow.invoices.add(inv)
        await sqlite_uow.commit()

    async with sqlite_session_factory() as session:
        result = await views.aged_receivables(session)

    for row in result:
        if str(row["id"]) == str(inv.id):
            assert row["aging_bucket"] == "current"
            return
    pytest.fail("invoice not found in aged receivables")
