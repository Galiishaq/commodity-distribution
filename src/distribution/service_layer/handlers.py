from datetime import datetime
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

async def register_operator(cmd: commands.RegisterOperator, uow: AbstractUnitOfWork, hasher, key_generator):
    async with uow:
        if await uow.operators.get_by_email(cmd.email):
            raise DuplicateEmail(cmd.email)
        op = model.Operator.register(cmd.name, cmd.email, cmd.password, hasher, key_generator)
        await uow.operators.add(op)
        await uow.commit()
    return op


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
