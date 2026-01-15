import pytest
from decimal import Decimal


async def _register_operator(client):
    r = await client.post("/operators", json={
        "name": "Admin", "email": "admin@co.com", "password": "secret"
    })
    assert r.status_code == 201
    return r.json()


async def _seed_all(client, api_key):
    headers = {"X-API-Key": api_key}

    r = await client.post("/customers", json={
        "name": "Accra Depot", "email": "depot@co.com", "phone": "0244",
        "region": "Greater Accra", "credit_limit": "0", "currency": "GHS",
    }, headers=headers)
    assert r.status_code == 201
    customer_id = r.json()["id"]

    r = await client.post("/products", json={
        "name": "Diesel", "sku": "DSL-001", "category": "fuel",
        "default_unit": "litres", "low_stock_threshold": "500",
    }, headers=headers)
    assert r.status_code == 201
    product_id = r.json()["id"]

    r = await client.post("/warehouses", json={
        "name": "Tema Depot", "location": "Tema",
    }, headers=headers)
    assert r.status_code == 201
    warehouse_id = r.json()["id"]

    return customer_id, product_id, warehouse_id


async def test_dispatch_lifecycle_creates_invoice(test_client):
    op = await _register_operator(test_client)
    api_key = op["api_key"]
    headers = {"X-API-Key": api_key}

    customer_id, product_id, warehouse_id = await _seed_all(test_client, api_key)

    # seed stock first
    await test_client.post(f"/warehouses/{warehouse_id}/stock", json={
        "product_id": product_id, "quantity": "5000", "unit": "litres",
        "supplier_name": "BOST", "reference_no": "GRN-001",
    }, headers=headers)

    # create dispatch
    r = await test_client.post("/dispatches", json={
        "warehouse_id": warehouse_id, "product_id": product_id, "customer_id": customer_id,
        "quantity": "100", "unit": "litres", "unit_price": "5", "currency": "GHS",
        "driver_name": "Kofi Ansa", "vehicle_ref": "GH-1234",
    }, headers=headers)
    assert r.status_code == 201
    dispatch_id = r.json()["id"]
    assert r.json()["status"] == "pending"

    # mark in transit
    r = await test_client.patch(f"/dispatches/{dispatch_id}/transit", headers=headers)
    assert r.status_code == 200
    assert r.json()["status"] == "in_transit"

    # confirm delivery
    r = await test_client.patch(f"/dispatches/{dispatch_id}/delivery", json={
        "confirmed_quantity": "90", "confirmed_by": "Supervisor",
    }, headers=headers)
    assert r.status_code == 200
    assert r.json()["status"] == "delivered"


async def test_dispatch_requires_api_key(test_client):
    r = await test_client.post("/dispatches", json={
        "warehouse_id": "00000000-0000-0000-0000-000000000001",
        "product_id": "00000000-0000-0000-0000-000000000002",
        "customer_id": "00000000-0000-0000-0000-000000000003",
        "quantity": "100", "unit": "litres", "unit_price": "5", "currency": "GHS",
        "driver_name": "Kofi", "vehicle_ref": "GH-1",
    })
    assert r.status_code == 401


async def test_create_dispatch_warehouse_not_found(test_client):
    op = await _register_operator(test_client)
    headers = {"X-API-Key": op["api_key"]}

    from uuid import uuid4
    r = await test_client.post("/dispatches", json={
        "warehouse_id": str(uuid4()),
        "product_id": str(uuid4()),
        "customer_id": str(uuid4()),
        "quantity": "100", "unit": "litres", "unit_price": "5", "currency": "GHS",
        "driver_name": "Kofi", "vehicle_ref": "GH-1",
    }, headers=headers)
    assert r.status_code == 404


async def test_confirm_delivery_generates_invoice_in_db(test_client):
    """After confirm_delivery, an invoice should exist retrievable via UoW."""
    op = await _register_operator(test_client)
    api_key = op["api_key"]
    headers = {"X-API-Key": api_key}

    customer_id, product_id, warehouse_id = await _seed_all(test_client, api_key)
    await test_client.post(f"/warehouses/{warehouse_id}/stock", json={
        "product_id": product_id, "quantity": "5000", "unit": "litres",
        "supplier_name": "BOST", "reference_no": "GRN-002",
    }, headers=headers)

    r = await test_client.post("/dispatches", json={
        "warehouse_id": warehouse_id, "product_id": product_id, "customer_id": customer_id,
        "quantity": "200", "unit": "litres", "unit_price": "4.5", "currency": "GHS",
        "driver_name": "Ama Sey", "vehicle_ref": "GH-9999",
    }, headers=headers)
    dispatch_id = r.json()["id"]
    await test_client.patch(f"/dispatches/{dispatch_id}/transit", headers=headers)
    r = await test_client.patch(f"/dispatches/{dispatch_id}/delivery", json={
        "confirmed_quantity": "180", "confirmed_by": "Manager",
    }, headers=headers)
    assert r.status_code == 200

    # verify invoice was persisted via uow
    from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork
    from uuid import UUID
    uow = AsyncSQLAlchemyUnitOfWork(test_client._transport.app.state.container.session_factory)
    async with uow:
        inv = await uow.invoices.get_by_dispatch_id(UUID(dispatch_id))
        assert inv is not None
        expected = (Decimal("180") * Decimal("4.5")).quantize(Decimal("0.01"))
        assert inv.total_amount.amount == expected
