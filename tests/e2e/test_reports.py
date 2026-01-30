import pytest
from decimal import Decimal
from uuid import uuid4


async def _setup_full_dispatch(client, headers):
    """Register customer, product, warehouse; create and deliver a dispatch. Returns ids."""
    suffix = str(uuid4())[:8]

    r = await client.post("/customers", json={
        "name": f"Kumasi Depot {suffix}", "email": f"kumasi-{suffix}@co.com",
        "phone": "0302", "region": "Ashanti", "credit_limit": "0", "currency": "GHS",
    }, headers=headers)
    customer_id = r.json()["id"]

    r = await client.post("/products", json={
        "name": f"Kerosene {suffix}", "sku": f"KER-{suffix}", "category": "fuel",
        "default_unit": "litres", "low_stock_threshold": "1000",
    }, headers=headers)
    product_id = r.json()["id"]

    r = await client.post("/warehouses", json={"name": f"Kumasi Hub {suffix}", "location": "Kumasi"}, headers=headers)
    warehouse_id = r.json()["id"]

    await client.post(f"/warehouses/{warehouse_id}/stock", json={
        "product_id": product_id, "quantity": "2000", "unit": "litres",
        "supplier_name": "BOST", "reference_no": f"REF-{suffix}",
    }, headers=headers)

    r = await client.post("/dispatches", json={
        "warehouse_id": warehouse_id, "product_id": product_id, "customer_id": customer_id,
        "quantity": "500", "unit": "litres", "unit_price": "3.5", "currency": "GHS",
        "driver_name": "Kwame Osei", "vehicle_ref": "GH-5678",
    }, headers=headers)
    dispatch_id = r.json()["id"]

    await client.patch(f"/dispatches/{dispatch_id}/transit", headers=headers)
    await client.patch(f"/dispatches/{dispatch_id}/delivery", json={
        "confirmed_quantity": "480", "confirmed_by": "Depot Manager",
    }, headers=headers)

    return customer_id, product_id, warehouse_id, dispatch_id


async def _get_invoice_id(test_client, session_factory, dispatch_id):
    from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork
    from uuid import UUID
    uow = AsyncSQLAlchemyUnitOfWork(session_factory)
    async with uow:
        inv = await uow.invoices.get_by_dispatch_id(UUID(dispatch_id))
        return str(inv.id) if inv else None


# ── payment recording ─────────────────────────────────────────────────────────

async def test_record_partial_payment(test_client, admin_headers):
    session_factory = test_client._transport.app.state.container.session_factory
    _, _, _, dispatch_id = await _setup_full_dispatch(test_client, admin_headers)
    invoice_id = await _get_invoice_id(test_client, session_factory, dispatch_id)

    r = await test_client.post(f"/invoices/{invoice_id}/payments", json={
        "amount": "500", "payment_reference": "PAY-001",
    }, headers=admin_headers)
    assert r.status_code == 200

    r = await test_client.get(f"/invoices/{invoice_id}", headers=admin_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data["payments"]) == 1
    assert float(data["amount_paid"]) == pytest.approx(500.0)


async def test_payment_reference_must_be_unique(test_client, admin_headers):
    session_factory = test_client._transport.app.state.container.session_factory
    _, _, _, dispatch_id = await _setup_full_dispatch(test_client, admin_headers)
    invoice_id = await _get_invoice_id(test_client, session_factory, dispatch_id)

    await test_client.post(f"/invoices/{invoice_id}/payments", json={
        "amount": "100", "payment_reference": "SAME-REF",
    }, headers=admin_headers)
    r = await test_client.post(f"/invoices/{invoice_id}/payments", json={
        "amount": "100", "payment_reference": "SAME-REF",
    }, headers=admin_headers)
    assert r.status_code == 422


# ── stock reports ─────────────────────────────────────────────────────────────

async def test_stock_levels_report(test_client, admin_headers):
    _, product_id, warehouse_id, _ = await _setup_full_dispatch(test_client, admin_headers)

    r = await test_client.get(f"/reports/stock-levels/{warehouse_id}", headers=admin_headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) > 0
    row = next(x for x in data if x["product_id"] == product_id)
    # 2000 received - 480 dispatched = 1520
    assert row["balance"] == pytest.approx(1520.0)


# ── low-stock alerts ──────────────────────────────────────────────────────────

async def test_low_stock_alert_triggered(test_client, admin_headers):
    """After dispatching > threshold, product should appear in low-stock."""
    _, product_id, warehouse_id, _ = await _setup_full_dispatch(test_client, admin_headers)
    suffix = str(uuid4())[:8]

    # second dispatch to bring balance below 1000 threshold (1520 - 600 = 920)
    r = await test_client.post("/customers", json={
        "name": f"C2 {suffix}", "email": f"c2-{suffix}@co.com", "phone": "0302",
        "region": "Ashanti", "credit_limit": "0", "currency": "GHS",
    }, headers=admin_headers)
    c2_id = r.json()["id"]

    r = await test_client.post("/dispatches", json={
        "warehouse_id": warehouse_id, "product_id": product_id,
        "customer_id": c2_id,
        "quantity": "600", "unit": "litres", "unit_price": "3.5", "currency": "GHS",
        "driver_name": "Ama", "vehicle_ref": "GH-001",
    }, headers=admin_headers)
    d2_id = r.json()["id"]
    await test_client.patch(f"/dispatches/{d2_id}/transit", headers=admin_headers)
    await test_client.patch(f"/dispatches/{d2_id}/delivery", json={
        "confirmed_quantity": "600", "confirmed_by": "M",
    }, headers=admin_headers)

    r = await test_client.get("/reports/low-stock", params={"warehouse_id": warehouse_id}, headers=admin_headers)
    assert r.status_code == 200
    data = r.json()
    product_ids = [x["product_id"] for x in data]
    assert product_id in product_ids
