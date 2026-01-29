from abc import ABC, abstractmethod
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from distribution.domain import model


# ── Abstract bases ────────────────────────────────────────────────────────────

class AbstractOperatorRepository(ABC):
    def __init__(self):
        self.seen: set[model.Operator] = set()

    async def add(self, operator: model.Operator):
        self.seen.add(operator)
        await self._add(operator)

    async def get_by_id(self, operator_id: UUID) -> model.Operator | None:
        op = await self._get_by_id(operator_id)
        if op:
            self.seen.add(op)
        return op

    @abstractmethod
    async def _add(self, operator: model.Operator): ...
    @abstractmethod
    async def _get_by_id(self, operator_id: UUID) -> model.Operator | None: ...
    @abstractmethod
    async def get_by_email(self, email: str) -> model.Operator | None: ...


class AbstractApiKeyRepository(ABC):
    @abstractmethod
    async def add(self, api_key: model.ApiKey) -> None: ...

    @abstractmethod
    async def get_by_id(self, api_key_id: UUID) -> model.ApiKey | None: ...

    @abstractmethod
    async def get_by_hash(self, key_hash: str) -> model.ApiKey | None: ...

    @abstractmethod
    async def list_active(self) -> list[model.ApiKey]: ...


class AbstractCustomerRepository(ABC):
    def __init__(self):
        self.seen: set[model.Customer] = set()

    async def add(self, customer: model.Customer):
        self.seen.add(customer)
        await self._add(customer)

    async def get_by_id(self, customer_id: UUID) -> model.Customer | None:
        c = await self._get_by_id(customer_id)
        if c:
            self.seen.add(c)
        return c

    @abstractmethod
    async def _add(self, customer: model.Customer): ...
    @abstractmethod
    async def _get_by_id(self, customer_id: UUID) -> model.Customer | None: ...
    @abstractmethod
    async def get_by_email(self, email: str) -> model.Customer | None: ...
    @abstractmethod
    async def list_all(self) -> list[model.Customer]: ...


class AbstractProductRepository(ABC):
    def __init__(self):
        self.seen: set[model.Product] = set()

    async def add(self, product: model.Product):
        self.seen.add(product)
        await self._add(product)

    async def get_by_id(self, product_id: UUID) -> model.Product | None:
        p = await self._get_by_id(product_id)
        if p:
            self.seen.add(p)
        return p

    @abstractmethod
    async def _add(self, product: model.Product): ...
    @abstractmethod
    async def _get_by_id(self, product_id: UUID) -> model.Product | None: ...
    @abstractmethod
    async def get_by_sku(self, sku: str) -> model.Product | None: ...
    @abstractmethod
    async def list_all(self) -> list[model.Product]: ...


class AbstractWarehouseRepository(ABC):
    def __init__(self):
        self.seen: set[model.Warehouse] = set()

    async def add(self, warehouse: model.Warehouse):
        self.seen.add(warehouse)
        await self._add(warehouse)

    async def get_by_id(self, warehouse_id: UUID) -> model.Warehouse | None:
        w = await self._get_by_id(warehouse_id)
        if w:
            self.seen.add(w)
        return w

    @abstractmethod
    async def _add(self, warehouse: model.Warehouse): ...
    @abstractmethod
    async def _get_by_id(self, warehouse_id: UUID) -> model.Warehouse | None: ...
    @abstractmethod
    async def list_all(self) -> list[model.Warehouse]: ...


class AbstractDispatchRepository(ABC):
    def __init__(self):
        self.seen: set[model.Dispatch] = set()

    async def add(self, dispatch: model.Dispatch):
        self.seen.add(dispatch)
        await self._add(dispatch)

    async def get_by_id(self, dispatch_id: UUID) -> model.Dispatch | None:
        d = await self._get_by_id(dispatch_id)
        if d:
            self.seen.add(d)
        return d

    @abstractmethod
    async def _add(self, dispatch: model.Dispatch): ...
    @abstractmethod
    async def _get_by_id(self, dispatch_id: UUID) -> model.Dispatch | None: ...
    @abstractmethod
    async def list_all(self, **filters) -> list[model.Dispatch]: ...


class AbstractInvoiceRepository(ABC):
    def __init__(self):
        self.seen: set[model.Invoice] = set()

    async def add(self, invoice: model.Invoice):
        self.seen.add(invoice)
        await self._add(invoice)

    async def get_by_id(self, invoice_id: UUID) -> model.Invoice | None:
        inv = await self._get_by_id(invoice_id)
        if inv:
            self.seen.add(inv)
        return inv

    @abstractmethod
    async def _add(self, invoice: model.Invoice): ...
    @abstractmethod
    async def _get_by_id(self, invoice_id: UUID) -> model.Invoice | None: ...
    @abstractmethod
    async def get_by_dispatch_id(self, dispatch_id: UUID) -> model.Invoice | None: ...
    @abstractmethod
    async def list_all(self, **filters) -> list[model.Invoice]: ...


class AbstractStockLedgerRepository(ABC):
    @abstractmethod
    async def add(self, entry: model.StockLedgerEntry): ...


class AbstractInvoicePaymentRepository(ABC):
    @abstractmethod
    async def add(self, payment: model.InvoicePayment): ...


# ── SQLAlchemy implementations ────────────────────────────────────────────────

class AsyncSQLAlchemyOperatorRepository(AbstractOperatorRepository):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self._session = session

    async def _add(self, operator: model.Operator):
        self._session.add(operator)

    async def _get_by_id(self, operator_id: UUID) -> model.Operator | None:
        return await self._session.get(model.Operator, str(operator_id))

    async def get_by_email(self, email: str) -> model.Operator | None:
        result = await self._session.execute(
            select(model.Operator).where(model.Operator.email == email)
        )
        return result.scalars().first()


class AsyncSQLAlchemyApiKeyRepository(AbstractApiKeyRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def add(self, api_key: model.ApiKey) -> None:
        self._session.add(api_key)

    async def get_by_id(self, api_key_id: UUID) -> model.ApiKey | None:
        return await self._session.get(model.ApiKey, str(api_key_id))

    async def get_by_hash(self, key_hash: str) -> model.ApiKey | None:
        result = await self._session.execute(
            select(model.ApiKey).where(model.ApiKey.key_hash == key_hash)
        )
        return result.scalars().first()

    async def list_active(self) -> list[model.ApiKey]:
        result = await self._session.execute(
            select(model.ApiKey).where(model.ApiKey.revoked_at.is_(None))
        )
        return list(result.scalars().all())


class AsyncSQLAlchemyCustomerRepository(AbstractCustomerRepository):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self._session = session

    async def _add(self, customer: model.Customer):
        self._session.add(customer)

    async def _get_by_id(self, customer_id: UUID) -> model.Customer | None:
        return await self._session.get(model.Customer, str(customer_id))

    async def get_by_email(self, email: str) -> model.Customer | None:
        result = await self._session.execute(
            select(model.Customer).where(model.Customer.email == email)
        )
        return result.scalars().first()

    async def list_all(self) -> list[model.Customer]:
        result = await self._session.execute(select(model.Customer))
        return list(result.scalars().all())


class AsyncSQLAlchemyProductRepository(AbstractProductRepository):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self._session = session

    async def _add(self, product: model.Product):
        self._session.add(product)

    async def _get_by_id(self, product_id: UUID) -> model.Product | None:
        return await self._session.get(model.Product, str(product_id))

    async def get_by_sku(self, sku: str) -> model.Product | None:
        result = await self._session.execute(
            select(model.Product).where(model.Product.sku == sku)
        )
        return result.scalars().first()

    async def list_all(self) -> list[model.Product]:
        result = await self._session.execute(select(model.Product))
        return list(result.scalars().all())


class AsyncSQLAlchemyWarehouseRepository(AbstractWarehouseRepository):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self._session = session

    async def _add(self, warehouse: model.Warehouse):
        self._session.add(warehouse)

    async def _get_by_id(self, warehouse_id: UUID) -> model.Warehouse | None:
        return await self._session.get(model.Warehouse, str(warehouse_id))

    async def list_all(self) -> list[model.Warehouse]:
        result = await self._session.execute(select(model.Warehouse))
        return list(result.scalars().all())


class AsyncSQLAlchemyDispatchRepository(AbstractDispatchRepository):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self._session = session

    async def _add(self, dispatch: model.Dispatch):
        self._session.add(dispatch)

    async def _get_by_id(self, dispatch_id: UUID) -> model.Dispatch | None:
        return await self._session.get(model.Dispatch, str(dispatch_id))

    async def list_all(self, **filters) -> list[model.Dispatch]:
        q = select(model.Dispatch)
        if "warehouse_id" in filters:
            q = q.where(model.Dispatch.warehouse_id == str(filters["warehouse_id"]))
        if "customer_id" in filters:
            q = q.where(model.Dispatch.customer_id == str(filters["customer_id"]))
        if "status" in filters:
            q = q.where(model.Dispatch.status == filters["status"])
        result = await self._session.execute(q)
        return list(result.scalars().all())


class AsyncSQLAlchemyInvoiceRepository(AbstractInvoiceRepository):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self._session = session

    async def _add(self, invoice: model.Invoice):
        self._session.add(invoice)

    async def _get_by_id(self, invoice_id: UUID) -> model.Invoice | None:
        return await self._session.get(model.Invoice, str(invoice_id))

    async def get_by_dispatch_id(self, dispatch_id: UUID) -> model.Invoice | None:
        result = await self._session.execute(
            select(model.Invoice).where(model.Invoice.dispatch_id == str(dispatch_id))
        )
        return result.scalars().first()

    async def list_all(self, **filters) -> list[model.Invoice]:
        q = select(model.Invoice)
        if "customer_id" in filters:
            q = q.where(model.Invoice.customer_id == str(filters["customer_id"]))
        if "status" in filters:
            q = q.where(model.Invoice.status == filters["status"])
        result = await self._session.execute(q)
        return list(result.scalars().all())


class AsyncSQLAlchemyStockLedgerRepository(AbstractStockLedgerRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def add(self, entry: model.StockLedgerEntry):
        self._session.add(entry)


class AsyncSQLAlchemyInvoicePaymentRepository(AbstractInvoicePaymentRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def add(self, payment: model.InvoicePayment):
        self._session.add(payment)
