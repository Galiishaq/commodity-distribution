from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, require_api_key

router = APIRouter(prefix="/products", tags=["products"])


class CreateProductRequest(BaseModel):
    name: str
    sku: str
    category: str
    default_unit: str
    low_stock_threshold: Decimal


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_key)])
async def create_product(body: CreateProductRequest, bus=Depends(get_bus)):
    try:
        results = await bus.handle(
            commands.CreateProduct(
                body.name, body.sku, body.category,
                body.default_unit, body.low_stock_threshold,
            )
        )
    except handlers.DuplicateSku:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU already exists")
    p = results[0]
    return {"id": str(p.id), "name": p.name, "sku": p.sku, "category": p.category}
