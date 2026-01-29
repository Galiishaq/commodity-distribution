from datetime import datetime, timezone
from uuid import uuid4

from distribution.domain import commands, events, model
from distribution.service_layer.unit_of_work import AbstractUnitOfWork


class DuplicateEmail(Exception):
    pass


class DuplicateSku(Exception):
    pass


class InvalidCredentials(Exception):
    pass


class WarehouseNotFound(Exception):
    pass


class ProductNotFound(Exception):
    pass


class CustomerNotFound(Exception):
    pass


class DispatchNotFound(Exception):
    pass


class InvoiceNotFound(Exception):
    pass


# ── Operator & Customer ───────────────────────────────────────────────────────

async def register_operator(cmd: commands.RegisterOperator, uow: AbstractUnitOfWork, hasher):
    async with uow:
        if await uow.operators.get_by_email(cmd.email):
            raise DuplicateEmail(cmd.email)
        op = model.Operator.register(cmd.name, cmd.email, cmd.password, hasher, role=cmd.role)
        await uow.operators.add(op)
        await uow.commit()
    return op


class ApiKeyNotFound(Exception):
    pass


async def create_api_key(cmd: commands.CreateApiKey, uow: AbstractUnitOfWork, key_generator):
    raw_key = key_generator.generate()
    async with uow:
        api_key = model.ApiKey.create(cmd.name, cmd.created_by_id, raw_key)
        await uow.api_keys.add(api_key)
        await uow.commit()
    return api_key, raw_key


async def revoke_api_key(cmd: commands.RevokeApiKey, uow: AbstractUnitOfWork):
    async with uow:
        api_key = await uow.api_keys.get_by_id(cmd.api_key_id)
        if not api_key:
            raise ApiKeyNotFound(cmd.api_key_id)
        api_key.revoke()
        await uow.commit()


async def authenticate_operator(cmd: commands.AuthenticateOperator, uow: AbstractUnitOfWork, hasher, token_issuer) -> str:
    async with uow:
        op = await uow.operators.get_by_email(cmd.email)
        if not op or not op.verify_password(cmd.password, hasher):
            raise InvalidCredentials()
        return token_issuer.issue(str(op.id))


async def register_customer(cmd: commands.RegisterCustomer, uow: AbstractUnitOfWork):
    async with uow:
        if await uow.customers.get_by_email(cmd.email):
            raise DuplicateEmail(cmd.email)
        customer = model.Customer.register(
            cmd.name, cmd.email, cmd.phone, cmd.region, cmd.credit_limit, cmd.currency
        )
        await uow.customers.add(customer)
        await uow.commit()
    return customer


# ── Product & Warehouse ───────────────────────────────────────────────────────

async def create_product(cmd: commands.CreateProduct, uow: AbstractUnitOfWork):
    async with uow:
        if await uow.products.get_by_sku(cmd.sku):
            raise DuplicateSku(cmd.sku)
        product = model.Product.create(
            cmd.name, cmd.sku, cmd.category, cmd.default_unit, cmd.low_stock_threshold
        )
        await uow.products.add(product)
        await uow.commit()
    return product


async def create_warehouse(cmd: commands.CreateWarehouse, uow: AbstractUnitOfWork):
    async with uow:
        warehouse = model.Warehouse.create(cmd.name, cmd.location, cmd.operator_id)
        await uow.warehouses.add(warehouse)
        await uow.commit()
    return warehouse


async def receive_stock(cmd: commands.ReceiveStock, uow: AbstractUnitOfWork):
    async with uow:
        warehouse = await uow.warehouses.get_by_id(cmd.warehouse_id)
        if not warehouse:
            raise WarehouseNotFound(cmd.warehouse_id)
        if not await uow.products.get_by_id(cmd.product_id):
            raise ProductNotFound(cmd.product_id)
        warehouse.receive_stock(
            cmd.product_id,
            model.Quantity(cmd.quantity, cmd.unit),
            cmd.supplier_name,
            cmd.reference_no,
        )
        await uow.commit()


# ── Dispatch ──────────────────────────────────────────────────────────────────

async def create_dispatch(cmd: commands.CreateDispatch, uow: AbstractUnitOfWork):
    async with uow:
        if not await uow.warehouses.get_by_id(cmd.warehouse_id):
            raise WarehouseNotFound(cmd.warehouse_id)
        if not await uow.customers.get_by_id(cmd.customer_id):
            raise CustomerNotFound(cmd.customer_id)
        if not await uow.products.get_by_id(cmd.product_id):
            raise ProductNotFound(cmd.product_id)
        dispatch = model.Dispatch.create(
            warehouse_id=cmd.warehouse_id,
            product_id=cmd.product_id,
            customer_id=cmd.customer_id,
            quantity=cmd.quantity,
            unit=cmd.unit,
            unit_price=cmd.unit_price,
            currency=cmd.currency,
            driver_name=cmd.driver_name,
            vehicle_ref=cmd.vehicle_ref,
        )
        await uow.dispatches.add(dispatch)
        await uow.commit()
    return dispatch


async def mark_in_transit(cmd: commands.MarkInTransit, uow: AbstractUnitOfWork):
    async with uow:
        dispatch = await uow.dispatches.get_by_id(cmd.dispatch_id)
        if not dispatch:
            raise DispatchNotFound(cmd.dispatch_id)
        dispatch.mark_in_transit()
        await uow.commit()


async def confirm_delivery(cmd: commands.ConfirmDelivery, uow: AbstractUnitOfWork):
    async with uow:
        dispatch = await uow.dispatches.get_by_id(cmd.dispatch_id)
        if not dispatch:
            raise DispatchNotFound(cmd.dispatch_id)
        dispatch.confirm_delivery(cmd.confirmed_quantity, cmd.confirmed_by)
        await uow.commit()
    return dispatch


# ── Invoice ───────────────────────────────────────────────────────────────────

async def record_payment(cmd: commands.RecordPayment, uow: AbstractUnitOfWork):
    async with uow:
        invoice = await uow.invoices.get_by_id(cmd.invoice_id)
        if not invoice:
            raise InvoiceNotFound(cmd.invoice_id)
        invoice.record_payment(cmd.amount, cmd.payment_reference)
        payment = model.InvoicePayment(
            id=uuid4(),
            invoice_id=invoice.id,
            amount=cmd.amount,
            currency=invoice.total_amount.currency,
            payment_reference=cmd.payment_reference,
            recorded_at=datetime.now(timezone.utc),
        )
        await uow.invoice_payments.add(payment)
        await uow.commit()


# ── Event handlers ────────────────────────────────────────────────────────────

async def record_stock_receipt_entry(event: events.StockReceived, uow: AbstractUnitOfWork):
    async with uow:
        receipt_ref = uuid4()
        await uow.stock_ledger.add(model.StockLedgerEntry.receipt(
            warehouse_id=event.warehouse_id,
            product_id=event.product_id,
            quantity=event.quantity,
            unit=event.unit,
            reference_id=receipt_ref,
            note=f"Stock receipt from {event.supplier_name} — ref {event.reference_no}",
        ))
        await uow.commit()


async def generate_invoice(event: events.DeliveryConfirmed, uow: AbstractUnitOfWork):
    async with uow:
        if await uow.invoices.get_by_dispatch_id(event.dispatch_id):
            return
        invoice = model.Invoice.generate(
            dispatch_id=event.dispatch_id,
            customer_id=event.customer_id,
            total_amount=event.total_amount,
            currency=event.currency,
        )
        await uow.invoices.add(invoice)
        await uow.commit()


async def record_stock_dispatch_entry(event: events.DeliveryConfirmed, uow: AbstractUnitOfWork):
    async with uow:
        await uow.stock_ledger.add(model.StockLedgerEntry.dispatch(
            warehouse_id=event.warehouse_id,
            product_id=event.product_id,
            quantity=event.confirmed_quantity,
            unit=event.unit,
            reference_id=event.dispatch_id,
            note=f"Dispatched to customer — confirmed by {event.confirmed_by}",
        ))
        await uow.commit()
