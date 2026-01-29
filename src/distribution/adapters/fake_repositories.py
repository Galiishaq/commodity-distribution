from uuid import UUID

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
)
from distribution.domain import model


class FakeOperatorRepository(AbstractOperatorRepository):
    def __init__(self):
        super().__init__()
        self._store: dict[str, model.Operator] = {}

    async def _add(self, operator: model.Operator):
        self._store[str(operator.id)] = operator

    async def _get_by_id(self, operator_id: UUID) -> model.Operator | None:
        return self._store.get(str(operator_id))

    async def get_by_email(self, email: str) -> model.Operator | None:
        return next((o for o in self._store.values() if o.email == email), None)


class FakeApiKeyRepository(AbstractApiKeyRepository):
    def __init__(self):
        self._store: dict[str, model.ApiKey] = {}

    async def add(self, api_key: model.ApiKey) -> None:
        self._store[str(api_key.id)] = api_key

    async def get_by_id(self, api_key_id: UUID) -> model.ApiKey | None:
        return self._store.get(str(api_key_id))

    async def get_by_hash(self, key_hash: str) -> model.ApiKey | None:
        return next((k for k in self._store.values() if k.key_hash == key_hash), None)

    async def list_active(self) -> list[model.ApiKey]:
        return [k for k in self._store.values() if k.is_active]


class FakeCustomerRepository(AbstractCustomerRepository):
    def __init__(self):
        super().__init__()
        self._store: dict[str, model.Customer] = {}

    async def _add(self, customer: model.Customer):
        self._store[str(customer.id)] = customer

    async def _get_by_id(self, customer_id: UUID) -> model.Customer | None:
        return self._store.get(str(customer_id))

    async def get_by_email(self, email: str) -> model.Customer | None:
        return next((c for c in self._store.values() if c.email == email), None)

    async def list_all(self) -> list[model.Customer]:
        return list(self._store.values())


class FakeProductRepository(AbstractProductRepository):
    def __init__(self):
        super().__init__()
        self._store: dict[str, model.Product] = {}

    async def _add(self, product: model.Product):
        self._store[str(product.id)] = product

    async def _get_by_id(self, product_id: UUID) -> model.Product | None:
        return self._store.get(str(product_id))

    async def get_by_sku(self, sku: str) -> model.Product | None:
        return next((p for p in self._store.values() if p.sku == sku), None)

    async def list_all(self) -> list[model.Product]:
        return list(self._store.values())


class FakeWarehouseRepository(AbstractWarehouseRepository):
    def __init__(self):
        super().__init__()
        self._store: dict[str, model.Warehouse] = {}

    async def _add(self, warehouse: model.Warehouse):
        self._store[str(warehouse.id)] = warehouse

    async def _get_by_id(self, warehouse_id: UUID) -> model.Warehouse | None:
        return self._store.get(str(warehouse_id))

    async def list_all(self) -> list[model.Warehouse]:
        return list(self._store.values())


class FakeDispatchRepository(AbstractDispatchRepository):
    def __init__(self):
        super().__init__()
        self._store: dict[str, model.Dispatch] = {}

    async def _add(self, dispatch: model.Dispatch):
        self._store[str(dispatch.id)] = dispatch

    async def _get_by_id(self, dispatch_id: UUID) -> model.Dispatch | None:
        return self._store.get(str(dispatch_id))

    async def list_all(self, **filters) -> list[model.Dispatch]:
        items = list(self._store.values())
        if "warehouse_id" in filters:
            items = [d for d in items if str(d.warehouse_id) == str(filters["warehouse_id"])]
        if "customer_id" in filters:
            items = [d for d in items if str(d.customer_id) == str(filters["customer_id"])]
        if "status" in filters:
            items = [d for d in items if d.status == filters["status"]]
        return items


class FakeInvoiceRepository(AbstractInvoiceRepository):
    def __init__(self):
        super().__init__()
        self._store: dict[str, model.Invoice] = {}

    async def _add(self, invoice: model.Invoice):
        self._store[str(invoice.id)] = invoice

    async def _get_by_id(self, invoice_id: UUID) -> model.Invoice | None:
        return self._store.get(str(invoice_id))

    async def get_by_dispatch_id(self, dispatch_id: UUID) -> model.Invoice | None:
        return next((i for i in self._store.values() if str(i.dispatch_id) == str(dispatch_id)), None)

    async def list_all(self, **filters) -> list[model.Invoice]:
        items = list(self._store.values())
        if "customer_id" in filters:
            items = [i for i in items if str(i.customer_id) == str(filters["customer_id"])]
        if "status" in filters:
            items = [i for i in items if i.status == filters["status"]]
        return items


class FakeStockLedgerRepository(AbstractStockLedgerRepository):
    def __init__(self):
        self._entries: list[model.StockLedgerEntry] = []

    async def add(self, entry: model.StockLedgerEntry):
        self._entries.append(entry)


class FakeInvoicePaymentRepository(AbstractInvoicePaymentRepository):
    def __init__(self):
        self._payments: list[model.InvoicePayment] = []

    async def add(self, payment: model.InvoicePayment):
        self._payments.append(payment)
