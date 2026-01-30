from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, require_admin
from distribution.service_layer.unit_of_work import AsyncSQLAlchemyUnitOfWork

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class CreateApiKeyRequest(BaseModel):
    name: str


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_api_key(
    body: CreateApiKeyRequest,
    request: Request,
    bus=Depends(get_bus),
    admin=Depends(require_admin),
):
    results = await bus.handle(commands.CreateApiKey(name=body.name, created_by_id=admin.id))
    api_key, raw_key = results[0]
    return {
        "id": str(api_key.id),
        "name": api_key.name,
        "prefix": api_key.prefix,
        "key": raw_key,
        "created_at": api_key.created_at.isoformat(),
        "note": "Store this key securely — it will not be shown again.",
    }


@router.get("")
async def list_api_keys(request: Request, admin=Depends(require_admin)):
    session_factory = request.app.state.container.session_factory
    async with AsyncSQLAlchemyUnitOfWork(session_factory) as uow:
        keys = await uow.api_keys.list_active()
        return [
            {
                "id": str(k.id),
                "name": k.name,
                "prefix": k.prefix,
                "created_by_id": str(k.created_by_id),
                "created_at": k.created_at.isoformat(),
            }
            for k in keys
        ]


@router.delete("/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    api_key_id: UUID,
    bus=Depends(get_bus),
    admin=Depends(require_admin),
):
    try:
        await bus.handle(commands.RevokeApiKey(api_key_id=api_key_id))
    except handlers.ApiKeyNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
