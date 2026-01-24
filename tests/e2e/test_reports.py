import pytest
from decimal import Decimal


async def _setup_full_dispatch(client, api_key):
    """Register customer, product, warehouse; create and deliver a dispatch. Returns ids."""
    headers = {"X-API-Key": api_key}

    r = await client.post("/customers", json={
        "name": "Kumasi Depot", "email": f"kumasi-{api_key[:4]}@co.com",
        "phone": "0302", "region": "Ashanti", "credit_limit": "0", "currency": "GHS",
    }, headers=headers)
    customer_id = r.json()["id"]

    r = await client.post("/products", json={
        "name": "Kerosene", "sku": f"KER-{api_key[:4]}", "category": "fuel",
        "default_unit": "litres", "low_stock_threshold": "1000",
    }, headers=headers)
    product_id = r.json()["id"]

    r = await client.post("/warehouses", json={"name": "Kumasi Hub", "location": "Kumasi"}, headers=headers)
    warehouse_id = r.json()["id"]

    await client.post(f"/warehouses/{warehouse_id}/stock", json={
        "product_id": product_id, "quantity": "2000", "unit": "litres",
        "supplier_name": "BOST", "reference_no": f"REF-{api_key[:4]}",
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

async def test_record_partial_payment(test_client):
    op = (await test_client.post("/operators", json={
        "name": "Pay Tester", "email": "pay@co.com", "password": "pw",
    })).json()
    api_key = op["api_key"]
    headers = {"X-API-Key": api_key}
    session_factory = test_client._transport.app.state.container.session_factory
    _, _, _, dispatch_id = await _setup_full_dispatch(test_client, api_key)
    invoice_id = await _get_invoice_id(test_client, session_factory, dispatch_id)

    r = await test_client.post(f"/invoices/{invoice_id}/payments", json={
        "amount": "500", "payment_reference": "PAY-001",
    }, headers=headers)
    assert r.status_code == 200

    r = await test_client.get(f"/invoices/{invoice_id}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data["payments"]) == 1
    assert float(data["amount_paid"]) == pytest.approx(500.0)


async def test_payment_reference_must_be_unique(test_client):
    op = (await test_client.post("/operators", json={
        "name": "DupPay", "email": "duppay@co.com", "password": "pw",
    })).json()
    api_key = op["api_key"]
    headers = {"X-API-Key": api_key}
    session_factory = test_client._transport.app.state.container.session_factory
    _, _, _, dispatch_id = await _setup_full_dispatch(test_client, api_key)
    invoice_id = await _get_invoice_id(test_client, session_factory, dispatch_id)

    await test_client.post(f"/invoices/{invoice_id}/payments", json={
        "amount": "100", "payment_reference": "SAME-REF",
    }, headers=headers)
    r = await test_client.post(f"/invoices/{invoice_id}/payments", json={
        "amount": "100", "payment_reference": "SAME-REF",
    }, headers=headers)
    assert r.status_code == 422


# ── stock reports ─────────────────────────────────────────────────────────────

async def test_stock_levels_report(test_client):
    op = (await test_client.post("/operators", json={
        "name": "Stock User", "email": "stock@co.com", "password": "pw",
    })).json()
    api_key = op["api_key"]
    headers = {"X-API-Key": api_key}
    _, product_id, warehouse_id, _ = await _setup_full_dispatch(test_client, api_key)

    r = await test_client.get(f"/reports/stock-levels/{warehouse_id}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) > 0
    row = next(x for x in data if x["product_id"] == product_id)
    # 2000 received - 480 dispatched = 1520
    assert row["balance"] == pytest.approx(1520.0)


# ── low-stock alerts ──────────────────────────────────────────────────────────

async def test_low_stock_alert_triggered(test_client):
    """After dispatching > threshold, product should appear in low-stock."""
    op = (await test_client.post("/operators", json={
        "name": "Alert User", "email": "alert@co.com", "password": "pw",
    })).json()
    api_key = op["api_key"]
    headers = {"X-API-Key": api_key}
    # threshold is 1000, we receive 2000, dispatch 480 → balance 1520 (above threshold)
    # need to dispatch more to go below 1000
    _, product_id, warehouse_id, dispatch_id = await _setup_full_dispatch(test_client, api_key)

    # second dispatch to bring below threshold
    r = await test_client.post("/dispatches", json={
        "warehouse_id": warehouse_id, "product_id": product_id,
        "customer_id": (await test_client.post("/customers", json={
            "name": "C2", "email": f"c2-{api_key[:4]}@co.com", "phone": "0302",
            "region": "Ashanti", "credit_limit": "0", "currency": "GHS",
        }, headers=headers)).json()["id"],
        "quantity": "600", "unit": "litres", "unit_price": "3.5", "currency": "GHS",
        "driver_name": "Ama", "vehicle_ref": "GH-001",
    }, headers=headers)
    d2_id = r.json()["id"]
    await test_client.patch(f"/dispatches/{d2_id}/transit", headers=headers)
    await test_client.patch(f"/dispatches/{d2_id}/delivery", json={
        "confirmed_quantity": "600", "confirmed_by": "M",
    }, headers=headers)

    r = await test_client.get("/reports/low-stock", params={"warehouse_id": warehouse_id}, headers=headers)
    assert r.status_code == 200
    data = r.json()
    product_ids = [x["product_id"] for x in data]
    assert product_id in product_ids
