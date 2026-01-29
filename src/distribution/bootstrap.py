import inspect
from dataclasses import dataclass
from typing import Callable

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from distribution.adapters import orm
from distribution.adapters.security import ApiKeyGenerator, BcryptHasher, JWTIssuer
from distribution.config import get_jwt_algorithm, get_jwt_expiry_minutes, get_jwt_secret, get_postgres_uri
from distribution.domain import commands, events
from distribution.service_layer import handlers
from distribution.service_layer.messagebus import AsyncMessageBus
from distribution.service_layer.unit_of_work import AbstractUnitOfWork, AsyncSQLAlchemyUnitOfWork


@dataclass
class AppContainer:
    bus: AsyncMessageBus
    token_issuer: JWTIssuer
    session_factory: async_sessionmaker


def inject_dependencies(handler: Callable, dependencies: dict) -> Callable:
    params = inspect.signature(handler).parameters
    deps = {k: v for k, v in dependencies.items() if k in params}

    async def wrapper(message):
        return await handler(message, **deps)

    return wrapper


def bootstrap(
    start_orm: bool = True,
    uow: AbstractUnitOfWork | None = None,
    _hasher=None,
    _key_generator=None,
    _token_issuer=None,
    db_url: str | None = None,
) -> AppContainer:
    if start_orm:
        orm.start_mappers()

    engine = create_async_engine(db_url or get_postgres_uri())
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    hasher = _hasher or BcryptHasher()
    key_generator = _key_generator or ApiKeyGenerator()
    token_issuer = _token_issuer or JWTIssuer(
        get_jwt_secret(), get_jwt_algorithm(), get_jwt_expiry_minutes()
    )

    if uow is None:
        uow = AsyncSQLAlchemyUnitOfWork(session_factory)

    dependencies = {
        "uow": uow,
        "hasher": hasher,
        "key_generator": key_generator,
        "token_issuer": token_issuer,
    }

    command_handlers = {
        commands.RegisterOperator:     inject_dependencies(handlers.register_operator, dependencies),
        commands.CreateApiKey:         inject_dependencies(handlers.create_api_key, dependencies),
        commands.RevokeApiKey:         inject_dependencies(handlers.revoke_api_key, dependencies),
        commands.AuthenticateOperator: inject_dependencies(handlers.authenticate_operator, dependencies),
        commands.RegisterCustomer:     inject_dependencies(handlers.register_customer, dependencies),
        commands.CreateProduct:        inject_dependencies(handlers.create_product, dependencies),
        commands.CreateWarehouse:      inject_dependencies(handlers.create_warehouse, dependencies),
        commands.ReceiveStock:         inject_dependencies(handlers.receive_stock, dependencies),
        commands.CreateDispatch:       inject_dependencies(handlers.create_dispatch, dependencies),
        commands.MarkInTransit:        inject_dependencies(handlers.mark_in_transit, dependencies),
        commands.ConfirmDelivery:      inject_dependencies(handlers.confirm_delivery, dependencies),
        commands.RecordPayment:        inject_dependencies(handlers.record_payment, dependencies),
    }

    event_handlers = {
        events.StockReceived: [
            inject_dependencies(handlers.record_stock_receipt_entry, dependencies),
        ],
        events.DeliveryConfirmed: [
            inject_dependencies(handlers.generate_invoice, dependencies),
            inject_dependencies(handlers.record_stock_dispatch_entry, dependencies),
        ],
    }

    bus = AsyncMessageBus(uow=uow, command_handlers=command_handlers, event_handlers=event_handlers)
    return AppContainer(bus=bus, token_issuer=token_issuer, session_factory=session_factory)
