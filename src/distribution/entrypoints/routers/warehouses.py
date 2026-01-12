from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, require_api_key

router = APIRouter(prefix="/warehouses", tags=["warehouses"])


class CreateWarehouseRequest(BaseModel):
    name: str
    location: str


class ReceiveStockRequest(BaseModel):
    product_id: UUID
    quantity: Decimal
    unit: str
    supplier_name: str
    reference_no: str


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_warehouse(
    body: CreateWarehouseRequest,
    bus=Depends(get_bus),
    operator=Depends(require_api_key),
):
    results = await bus.handle(commands.CreateWarehouse(body.name, body.location, operator.id))
    wh = results[0]
    return {"id": str(wh.id), "name": wh.name, "location": wh.location}


@router.post("/{warehouse_id}/stock", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_key)])
async def receive_stock(warehouse_id: UUID, body: ReceiveStockRequest, bus=Depends(get_bus)):
    try:
        await bus.handle(
            commands.ReceiveStock(
                warehouse_id, body.product_id, body.quantity,
                body.unit, body.supplier_name, body.reference_no,
            )
        )
    except handlers.WarehouseNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found")
    except handlers.ProductNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return {"status": "ok"}
