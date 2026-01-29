import pytest
from decimal import Decimal
from uuid import uuid4

from distribution.domain import model


# ── Operator repository ───────────────────────────────────────────────────────

async def test_can_save_and_retrieve_operator(sqlite_uow):
    from distribution.adapters.security import FakeHasher
    op = model.Operator.register("Alice", "alice@co.com", "pass", FakeHasher(), role="staff")
    async with sqlite_uow:
        await sqlite_uow.operators.add(op)
        await sqlite_uow.commit()

    async with sqlite_uow:
        retrieved = await sqlite_uow.operators.get_by_id(op.id)
        assert retrieved.email == "alice@co.com"
        assert retrieved.name == "Alice"
        assert retrieved.role == "staff"


async def test_get_operator_by_email(sqlite_uow):
    from distribution.adapters.security import FakeHasher
    op = model.Operator.register("Bob", "bob@co.com", "pass", FakeHasher(), role="admin")
    async with sqlite_uow:
        await sqlite_uow.operators.add(op)
        await sqlite_uow.commit()

    async with sqlite_uow:
        found = await sqlite_uow.operators.get_by_email("bob@co.com")
        assert found is not None
        assert found.name == "Bob"
        assert found.role == "admin"


async def test_can_save_and_retrieve_api_key(sqlite_uow):
    from distribution.adapters.security import FakeHasher, FakeApiKeyGenerator
    op = model.Operator.register("Carol", "carol@co.com", "pass", FakeHasher(), role="admin")
    async with sqlite_uow:
        await sqlite_uow.operators.add(op)
        await sqlite_uow.commit()

    raw_key = FakeApiKeyGenerator().generate()
    api_key = model.ApiKey.create("ERP System", op.id, raw_key)
    async with sqlite_uow:
        await sqlite_uow.api_keys.add(api_key)
        await sqlite_uow.commit()

    async with sqlite_uow:
        import hashlib
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        found = await sqlite_uow.api_keys.get_by_hash(key_hash)
        assert found is not None
        assert found.name == "ERP System"
        assert found.is_active

        active = await sqlite_uow.api_keys.list_active()
        assert len(active) == 1


# ── Customer repository ───────────────────────────────────────────────────────

async def test_can_save_and_retrieve_customer(sqlite_uow):
    customer = model.Customer.register("Depot", "depot@co.com", "0244", "Accra", Decimal("0"), "GHS")
    async with sqlite_uow:
        await sqlite_uow.customers.add(customer)
        await sqlite_uow.commit()

    async with sqlite_uow:
        retrieved = await sqlite_uow.customers.get_by_id(customer.id)
        assert retrieved.name == "Depot"
        assert retrieved.credit_limit == Decimal("0")


# ── Product repository ────────────────────────────────────────────────────────

async def test_can_save_and_retrieve_product(sqlite_uow):
    product = model.Product.create("Diesel", "DSL-001", "fuel", "litres", Decimal("500"))
    async with sqlite_uow:
        await sqlite_uow.products.add(product)
        await sqlite_uow.commit()

    product_id = product.id
    async with sqlite_uow:
        by_id = await sqlite_uow.products.get_by_id(product_id)
        by_sku = await sqlite_uow.products.get_by_sku("DSL-001")
        assert by_id.name == "Diesel"
        assert by_sku.id == product_id


# ── Warehouse repository ──────────────────────────────────────────────────────

async def test_can_save_and_retrieve_warehouse(sqlite_uow):
    wh = model.Warehouse.create("Tema Depot", "Tema", uuid4())
    async with sqlite_uow:
        await sqlite_uow.warehouses.add(wh)
        await sqlite_uow.commit()

    wh_id = wh.id
    async with sqlite_uow:
        retrieved = await sqlite_uow.warehouses.get_by_id(wh_id)
        assert retrieved.name == "Tema Depot"


# ── Dispatch repository ───────────────────────────────────────────────────────

async def test_can_save_and_retrieve_dispatch(sqlite_uow):
    d = model.Dispatch.create(uuid4(), uuid4(), uuid4(), Decimal("100"), "litres", Decimal("5"), "GHS", "Kofi", "GH-1")
    async with sqlite_uow:
        await sqlite_uow.dispatches.add(d)
        await sqlite_uow.commit()

    d_id = d.id
    async with sqlite_uow:
        retrieved = await sqlite_uow.dispatches.get_by_id(d_id)
        assert retrieved.driver_name == "Kofi"
        assert retrieved.quantity.amount == Decimal("100")


async def test_dispatch_status_persisted(sqlite_uow):
    d = model.Dispatch.create(uuid4(), uuid4(), uuid4(), Decimal("50"), "kg", Decimal("10"), "GHS", "Ama", "GH-2")
    d.mark_in_transit()
    async with sqlite_uow:
        await sqlite_uow.dispatches.add(d)
        await sqlite_uow.commit()

    d_id = d.id
    async with sqlite_uow:
        retrieved = await sqlite_uow.dispatches.get_by_id(d_id)
        assert retrieved.status == model.DispatchStatus.IN_TRANSIT


async def test_dispatch_list_filter_by_warehouse(sqlite_uow):
    wh_id = uuid4()
    d1 = model.Dispatch.create(wh_id, uuid4(), uuid4(), Decimal("100"), "litres", Decimal("5"), "GHS", "A", "GH-1")
    d2 = model.Dispatch.create(uuid4(), uuid4(), uuid4(), Decimal("100"), "litres", Decimal("5"), "GHS", "B", "GH-2")
    async with sqlite_uow:
        await sqlite_uow.dispatches.add(d1)
        await sqlite_uow.dispatches.add(d2)
        await sqlite_uow.commit()

    async with sqlite_uow:
        results = await sqlite_uow.dispatches.list_all(warehouse_id=wh_id)
        assert len(results) == 1
        assert results[0].driver_name == "A"


# ── Invoice repository ────────────────────────────────────────────────────────

async def test_can_save_and_retrieve_invoice(sqlite_uow):
    dispatch_id = uuid4()
    inv = model.Invoice.generate(dispatch_id, uuid4(), Decimal("1000"), "GHS")
    async with sqlite_uow:
        await sqlite_uow.invoices.add(inv)
        await sqlite_uow.commit()

    inv_id = inv.id
    async with sqlite_uow:
        by_id = await sqlite_uow.invoices.get_by_id(inv_id)
        by_dispatch = await sqlite_uow.invoices.get_by_dispatch_id(dispatch_id)
        assert by_id.total_amount.amount == Decimal("1000")
        assert by_dispatch.id == inv_id


# ── UoW transaction semantics ─────────────────────────────────────────────────

async def test_rollback_on_error(sqlite_uow):
    product = model.Product.create("Diesel", "DSL-ROLLBACK", "fuel", "litres", Decimal("100"))
    try:
        async with sqlite_uow:
            await sqlite_uow.products.add(product)
            raise RuntimeError("simulated error")
    except RuntimeError:
        pass

    async with sqlite_uow:
        result = await sqlite_uow.products.get_by_sku("DSL-ROLLBACK")
        assert result is None


async def test_committed_data_is_visible_in_new_session(sqlite_uow):
    product = model.Product.create("LPG", "LPG-001", "fuel", "cylinders", Decimal("50"))
    async with sqlite_uow:
        await sqlite_uow.products.add(product)
        await sqlite_uow.commit()

    async with sqlite_uow:
        found = await sqlite_uow.products.get_by_sku("LPG-001")
        assert found is not None
