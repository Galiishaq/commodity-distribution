from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status

from distribution.service_layer.messagebus import AsyncMessageBus


@dataclass
class AuthenticatedOperator:
    id: UUID
    name: str
    email: str
    api_key: str


def get_bus(request: Request) -> AsyncMessageBus:
    return request.app.state.container.bus


async def get_session(request: Request):
    session_factory = request.app.state.container.session_factory
    async with session_factory() as session:
        yield session


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
) -> AuthenticatedOperator:
    if not x_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key")

    from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork
    session_factory = request.app.state.container.session_factory
    async with AsyncSQLAlchemyUnitOfWork(session_factory) as uow:
        op = await uow.operators.get_by_api_key(x_api_key)
        if op is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
        # Extract attributes inside the session context before it closes
        authenticated = AuthenticatedOperator(id=op.id, name=op.name, email=op.email, api_key=op.api_key)

    return authenticated
