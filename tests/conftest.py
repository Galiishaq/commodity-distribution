import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from distribution.adapters.orm import metadata, start_mappers
from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork


@pytest_asyncio.fixture(scope="session", autouse=True)
def start_orm_once():
    start_mappers()


@pytest_asyncio.fixture
async def sqlite_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def sqlite_uow(sqlite_session_factory):
    return AsyncSQLAlchemyUnitOfWork(sqlite_session_factory)
