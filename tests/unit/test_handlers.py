import pytest
from decimal import Decimal
from datetime import datetime, timezone
from uuid import uuid4

from distribution.bootstrap import bootstrap
from distribution.domain import commands, model
from distribution.domain.model import DispatchStatus, InvoiceStatus
from distribution.service_layer import handlers
from distribution.service_layer.unit_of_work import FakeUnitOfWork
from distribution.adapters.security import FakeApiKeyGenerator, FakeHasher, FakeTokenIssuer


def make_bus(uow=None):
    return bootstrap(
        start_orm=False,
        uow=uow or FakeUnitOfWork(),
        _hasher=FakeHasher(),
        _key_generator=FakeApiKeyGenerator(),
        _token_issuer=FakeTokenIssuer(),
    ).bus


def _seed_warehouse(uow, wh_id=None):
    wh_id = wh_id or uuid4()
    uow.warehouses._store[str(wh_id)] = model.Warehouse(
        wh_id, "Tema Depot", "Tema", uuid4(), datetime.now(timezone.utc)
    )
    return wh_id


def _seed_product(uow, prod_id=None):
    prod_id = prod_id or uuid4()
    uow.products._store[str(prod_id)] = model.Product(
        prod_id, "Diesel", "DSL-001", "fuel", "litres", Decimal("500"), datetime.now(timezone.utc)
    )
    return prod_id


def _seed_customer(uow, cust_id=None):
    cust_id = cust_id or uuid4()
    uow.customers._store[str(cust_id)] = model.Customer(
        cust_id, "Accra Depot", "depot@co.com", "0244", "Accra", Decimal("0"), "GHS", datetime.now(timezone.utc)
    )
    return cust_id


# ── RegisterOperator ──────────────────────────────────────────────────────────

async def test_register_operator_adds_to_repo():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.RegisterOperator("Alice", "alice@co.com", "pass"))
    assert await uow.operators.get_by_email("alice@co.com") is not None


async def test_register_operator_has_role():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    results = await bus.handle(commands.RegisterOperator("Alice", "alice@co.com", "pass", "admin"))
    op = results[0]
    assert op.role == "admin"


async def test_create_api_key_returns_key_and_prefix():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    admin_id = (await bus.handle(commands.RegisterOperator("Admin", "admin@co.com", "pass", "admin")))[0].id
    results = await bus.handle(commands.CreateApiKey(name="ERP Integration", created_by_id=admin_id))
    api_key, raw_key = results[0]
    assert api_key.name == "ERP Integration"
    assert raw_key.startswith("test-api-key-")
    assert api_key.prefix == raw_key[:8]
    assert len(uow.api_keys._store) == 1


async def test_revoke_api_key_deactivates_it():
    from distribution.service_layer.handlers import ApiKeyNotFound
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    admin_id = (await bus.handle(commands.RegisterOperator("Admin", "admin@co.com", "pass", "admin")))[0].id
    results = await bus.handle(commands.CreateApiKey(name="Legacy Key", created_by_id=admin_id))
    api_key, _ = results[0]
    await bus.handle(commands.RevokeApiKey(api_key_id=api_key.id))
    stored = await uow.api_keys.get_by_id(api_key.id)
    assert not stored.is_active


async def test_revoke_nonexistent_key_raises():
    from distribution.service_layer.handlers import ApiKeyNotFound
    from uuid import uuid4
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    with pytest.raises(ApiKeyNotFound):
        await bus.handle(commands.RevokeApiKey(api_key_id=uuid4()))


async def test_duplicate_operator_email_raises():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.RegisterOperator("Alice", "alice@co.com", "pass"))
    with pytest.raises(handlers.DuplicateEmail):
        await bus.handle(commands.RegisterOperator("Bob", "alice@co.com", "pass"))


async def test_authenticate_operator_returns_token():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.RegisterOperator("Alice", "alice@co.com", "pass"))
    results = await bus.handle(commands.AuthenticateOperator("alice@co.com", "pass"))
    assert results[0].startswith("token:")


async def test_authenticate_operator_wrong_password_raises():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.RegisterOperator("Alice", "alice@co.com", "pass"))
    with pytest.raises(handlers.InvalidCredentials):
        await bus.handle(commands.AuthenticateOperator("alice@co.com", "wrong"))


# ── RegisterCustomer ──────────────────────────────────────────────────────────

async def test_register_customer_adds_to_repo():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.RegisterCustomer("Depot", "depot@co.com", "0244", "Accra", Decimal("0"), "GHS"))
    assert await uow.customers.get_by_email("depot@co.com") is not None


async def test_duplicate_customer_email_raises():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.RegisterCustomer("Depot", "depot@co.com", "0244", "Accra", Decimal("0"), "GHS"))
    with pytest.raises(handlers.DuplicateEmail):
        await bus.handle(commands.RegisterCustomer("Depot2", "depot@co.com", "0244", "Accra", Decimal("0"), "GHS"))


# ── CreateProduct ─────────────────────────────────────────────────────────────

async def test_create_product_adds_to_repo():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.CreateProduct("Diesel", "DSL-001", "fuel", "litres", Decimal("500")))
    assert await uow.products.get_by_sku("DSL-001") is not None


async def test_duplicate_sku_raises():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    await bus.handle(commands.CreateProduct("Diesel", "DSL-001", "fuel", "litres", Decimal("500")))
    with pytest.raises(handlers.DuplicateSku):
        await bus.handle(commands.CreateProduct("Diesel 2", "DSL-001", "fuel", "litres", Decimal("200")))


# ── CreateWarehouse / ReceiveStock ────────────────────────────────────────────

async def test_create_warehouse_adds_to_repo():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    op_id = uuid4()
    await bus.handle(commands.CreateWarehouse("Tema Depot", "Tema", op_id))
    assert len(uow.warehouses._store) == 1


async def test_receive_stock_raises_warehouse_not_found():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    with pytest.raises(handlers.WarehouseNotFound):
        await bus.handle(commands.ReceiveStock(uuid4(), uuid4(), Decimal("100"), "litres", "BOST", "GRN-1"))


async def test_receive_stock_writes_ledger_entry():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    wh_id = _seed_warehouse(uow)
    prod_id = _seed_product(uow)
    await bus.handle(commands.ReceiveStock(wh_id, prod_id, Decimal("5000"), "litres", "BOST", "GRN-001"))
    assert len(uow.stock_ledger._entries) == 1
    assert uow.stock_ledger._entries[0].entry_type == "receipt"


# ── CreateDispatch ────────────────────────────────────────────────────────────

async def test_create_dispatch_adds_to_repo():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    wh_id = _seed_warehouse(uow)
    prod_id = _seed_product(uow)
    cust_id = _seed_customer(uow)
    results = await bus.handle(commands.CreateDispatch(
        wh_id, prod_id, cust_id, Decimal("100"), "litres", Decimal("5"), "GHS", "Kofi", "GH-123"
    ))
    assert results[0].status == DispatchStatus.PENDING
    assert len(uow.dispatches._store) == 1


async def test_create_dispatch_raises_when_warehouse_missing():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    with pytest.raises(handlers.WarehouseNotFound):
        await bus.handle(commands.CreateDispatch(
            uuid4(), uuid4(), uuid4(), Decimal("100"), "litres", Decimal("5"), "GHS", "Kofi", "GH-123"
        ))


# ── MarkInTransit / ConfirmDelivery ───────────────────────────────────────────

async def _create_and_transit_dispatch(bus, uow):
    wh_id = _seed_warehouse(uow)
    prod_id = _seed_product(uow)
    cust_id = _seed_customer(uow)
    results = await bus.handle(commands.CreateDispatch(
        wh_id, prod_id, cust_id, Decimal("100"), "litres", Decimal("5"), "GHS", "Kofi", "GH-123"
    ))
    dispatch = results[0]
    await bus.handle(commands.MarkInTransit(dispatch.id))
    return dispatch


async def test_mark_in_transit():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    dispatch = await _create_and_transit_dispatch(bus, uow)
    d = await uow.dispatches.get_by_id(dispatch.id)
    assert d.status == DispatchStatus.IN_TRANSIT


async def test_confirm_delivery_generates_invoice():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    dispatch = await _create_and_transit_dispatch(bus, uow)
    await bus.handle(commands.ConfirmDelivery(dispatch.id, Decimal("80"), "supervisor"))
    assert len(uow.invoices._store) == 1
    inv = list(uow.invoices._store.values())[0]
    assert inv.total_amount.amount == Decimal("400.00")
    assert inv.status == InvoiceStatus.UNPAID


async def test_confirm_delivery_writes_stock_dispatch_entry():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    dispatch = await _create_and_transit_dispatch(bus, uow)
    await bus.handle(commands.ConfirmDelivery(dispatch.id, Decimal("80"), "supervisor"))
    dispatch_entries = [e for e in uow.stock_ledger._entries if e.entry_type == "dispatch"]
    assert len(dispatch_entries) == 1


async def test_confirm_delivery_idempotent_invoice():
    """Replaying DeliveryConfirmed must not create a second invoice."""
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    dispatch = await _create_and_transit_dispatch(bus, uow)
    await bus.handle(commands.ConfirmDelivery(dispatch.id, Decimal("80"), "supervisor"))
    # Manually replay the event
    from distribution.domain.events import DeliveryConfirmed
    ev = DeliveryConfirmed(
        dispatch_id=dispatch.id, warehouse_id=uuid4(), product_id=uuid4(),
        customer_id=uuid4(), confirmed_quantity=Decimal("80"),
        unit="litres", unit_price=Decimal("5"), currency="GHS",
        total_amount=Decimal("400"), confirmed_by="supervisor",
    )
    from distribution.service_layer.handlers import generate_invoice
    await generate_invoice(ev, uow)
    assert len(uow.invoices._store) == 1  # still one


# ── RecordPayment ─────────────────────────────────────────────────────────────

async def test_record_payment_partial():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    inv = model.Invoice.generate(uuid4(), uuid4(), Decimal("1000"), "GHS")
    uow.invoices._store[str(inv.id)] = inv
    await bus.handle(commands.RecordPayment(inv.id, Decimal("400"), "PAY-1"))
    assert inv.outstanding_balance == Decimal("600")
    assert inv.status == InvoiceStatus.PARTIALLY_PAID
    assert len(uow.invoice_payments._payments) == 1


async def test_record_payment_full_marks_paid():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    inv = model.Invoice.generate(uuid4(), uuid4(), Decimal("500"), "GHS")
    uow.invoices._store[str(inv.id)] = inv
    await bus.handle(commands.RecordPayment(inv.id, Decimal("300"), "PAY-1"))
    await bus.handle(commands.RecordPayment(inv.id, Decimal("200"), "PAY-2"))
    assert inv.status == InvoiceStatus.PAID


async def test_record_payment_invoice_not_found():
    uow = FakeUnitOfWork()
    bus = make_bus(uow)
    with pytest.raises(handlers.InvoiceNotFound):
        await bus.handle(commands.RecordPayment(uuid4(), Decimal("100"), "PAY-1"))
