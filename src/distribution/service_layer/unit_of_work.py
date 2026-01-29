from abc import ABC, abstractmethod

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from distribution.adapters.fake_repositories import (
    FakeApiKeyRepository,
    FakeCustomerRepository,
    FakeDispatchRepository,
    FakeInvoicePaymentRepository,
    FakeInvoiceRepository,
    FakeOperatorRepository,
    FakeProductRepository,
    FakeStockLedgerRepository,
    FakeWarehouseRepository,
)
from distribution.adapters.repository import (
    AbstractApiKeyRepository,
    AbstractCustomerRepository,
    AbstractDispatchRepository,
    AbstractInvoicePaymentRepository,
    AbstractInvoiceRepository,
    AbstractOperatorRepository,
    AbstractProductRepository,
    AbstractStockLedgerRepository,
    AbstractWarehouseRepository,
    AsyncSQLAlchemyApiKeyRepository,
    AsyncSQLAlchemyCustomerRepository,
    AsyncSQLAlchemyDispatchRepository,
    AsyncSQLAlchemyInvoicePaymentRepository,
    AsyncSQLAlchemyInvoiceRepository,
    AsyncSQLAlchemyOperatorRepository,
    AsyncSQLAlchemyProductRepository,
    AsyncSQLAlchemyStockLedgerRepository,
    AsyncSQLAlchemyWarehouseRepository,
)


class AbstractUnitOfWork(ABC):
    operators: AbstractOperatorRepository
    api_keys: AbstractApiKeyRepository
    customers: AbstractCustomerRepository
    products: AbstractProductRepository
    warehouses: AbstractWarehouseRepository
    dispatches: AbstractDispatchRepository
    invoices: AbstractInvoiceRepository
    stock_ledger: AbstractStockLedgerRepository
    invoice_payments: AbstractInvoicePaymentRepository

    async def __aenter__(self) -> "AbstractUnitOfWork":
        return self

    async def __aexit__(self, *args):
        await self.rollback()

    async def commit(self):
        await self._commit()

    def collect_new_events(self):
        for repo in (self.operators, self.customers, self.products,
                     self.warehouses, self.dispatches, self.invoices):
            for aggregate in repo.seen:
                while aggregate.events:
                    yield aggregate.events.pop(0)

    @abstractmethod
    async def _commit(self): ...

    @abstractmethod
    async def rollback(self): ...


class AsyncSQLAlchemyUnitOfWork(AbstractUnitOfWork):
    def __init__(self, session_factory: async_sessionmaker):
        self._session_factory = session_factory

    async def __aenter__(self) -> "AsyncSQLAlchemyUnitOfWork":
        self.session: AsyncSession = self._session_factory()
        self.operators = AsyncSQLAlchemyOperatorRepository(self.session)
        self.api_keys = AsyncSQLAlchemyApiKeyRepository(self.session)
        self.customers = AsyncSQLAlchemyCustomerRepository(self.session)
        self.products = AsyncSQLAlchemyProductRepository(self.session)
        self.warehouses = AsyncSQLAlchemyWarehouseRepository(self.session)
        self.dispatches = AsyncSQLAlchemyDispatchRepository(self.session)
        self.invoices = AsyncSQLAlchemyInvoiceRepository(self.session)
        self.stock_ledger = AsyncSQLAlchemyStockLedgerRepository(self.session)
        self.invoice_payments = AsyncSQLAlchemyInvoicePaymentRepository(self.session)
        return await super().__aenter__()

    async def __aexit__(self, *args):
        await super().__aexit__(*args)
        await self.session.close()

    async def _commit(self):
        await self.session.commit()

    async def rollback(self):
        await self.session.rollback()


class FakeUnitOfWork(AbstractUnitOfWork):
    def __init__(self):
        self.operators = FakeOperatorRepository()
        self.api_keys = FakeApiKeyRepository()
        self.customers = FakeCustomerRepository()
        self.products = FakeProductRepository()
        self.warehouses = FakeWarehouseRepository()
        self.dispatches = FakeDispatchRepository()
        self.invoices = FakeInvoiceRepository()
        self.stock_ledger = FakeStockLedgerRepository()
        self.invoice_payments = FakeInvoicePaymentRepository()
        self.committed = False

    async def _commit(self):
        self.committed = True

    async def rollback(self):
        pass
