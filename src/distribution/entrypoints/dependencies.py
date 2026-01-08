from fastapi import Depends, Header, HTTPException, Request, status

from distribution.service_layer.messagebus import AsyncMessageBus


def get_bus(request: Request) -> AsyncMessageBus:
    return request.app.state.container.bus


async def get_session(request: Request):
    session_factory = request.app.state.container.session_factory
    async with session_factory() as session:
        yield session


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
):
    if not x_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key")

    uow_factory = request.app.state.container.bus.uow.__class__
    session_factory = request.app.state.container.session_factory

    from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork
    uow = AsyncSQLAlchemyUnitOfWork(session_factory)
    async with uow:
        operator = await uow.operators.get_by_api_key(x_api_key)

    if operator is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")

    return operator
