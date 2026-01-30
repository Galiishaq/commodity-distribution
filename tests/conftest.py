import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from distribution.adapters.orm import metadata, start_mappers
from distribution.bootstrap import bootstrap
from distribution.entrypoints.app import app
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


@pytest_asyncio.fixture
async def test_client(sqlite_session_factory):
    """FastAPI test client wired to an in-memory SQLite database."""
    uow = AsyncSQLAlchemyUnitOfWork(sqlite_session_factory)
    container = bootstrap(start_orm=False, uow=uow, db_url="sqlite+aiosqlite:///:memory:")
    # Override session_factory so auth dependencies use the same DB
    container.session_factory = sqlite_session_factory
    app.state.container = container
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def admin_headers(test_client):
    """Seed an admin operator via the bus and return JWT auth headers."""
    from distribution.domain import commands
    container = test_client._transport.app.state.container
    await container.bus.handle(
        commands.RegisterOperator("Test Admin", "admin@test.com", "adminpass", role="admin")
    )
    r = await test_client.post("/operators/login", json={"email": "admin@test.com", "password": "adminpass"})
    assert r.status_code == 200
    token = r.json()["token"]
    return {"Authorization": f"Bearer {token}"}
