import hashlib
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from distribution.service_layer.messagebus import AsyncMessageBus

# Declared here so FastAPI registers them in the OpenAPI schema and Swagger
# shows the "Authorize" button with both options.
_bearer_scheme = HTTPBearer(auto_error=False)
_api_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass
class AuthenticatedOperator:
    id: UUID
    name: str
    email: str
    role: str


def get_bus(request: Request) -> AsyncMessageBus:
    return request.app.state.container.bus


async def get_session(request: Request):
    session_factory = request.app.state.container.session_factory
    async with session_factory() as session:
        yield session


async def _validate_jwt(request: Request, token: str) -> AuthenticatedOperator:
    from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork
    container = request.app.state.container
    try:
        operator_id = container.token_issuer.decode(token)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    async with AsyncSQLAlchemyUnitOfWork(container.session_factory) as uow:
        op = await uow.operators.get_by_id(UUID(operator_id))
        if op is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Operator not found")
        authenticated = AuthenticatedOperator(id=op.id, name=op.name, email=op.email, role=op.role)
    return authenticated


async def _validate_api_key(request: Request, raw_key: str) -> AuthenticatedOperator:
    from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    session_factory = request.app.state.container.session_factory
    async with AsyncSQLAlchemyUnitOfWork(session_factory) as uow:
        api_key = await uow.api_keys.get_by_hash(key_hash)
        if api_key is None or not api_key.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key")
        op = await uow.operators.get_by_id(api_key.created_by_id)
        if op is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key owner not found")
        authenticated = AuthenticatedOperator(id=op.id, name=op.name, email=op.email, role="machine")
    return authenticated


async def require_auth(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    api_key: str | None = Depends(_api_key_scheme),
) -> AuthenticatedOperator:
    if credentials:
        return await _validate_jwt(request, credentials.credentials)
    if api_key:
        return await _validate_api_key(request, api_key)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required (Bearer token or X-API-Key)",
    )


async def require_jwt(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedOperator:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    return await _validate_jwt(request, credentials.credentials)


async def require_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedOperator:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    operator = await _validate_jwt(request, credentials.credentials)
    if operator.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return operator
