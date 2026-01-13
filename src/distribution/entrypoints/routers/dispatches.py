from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, require_api_key

router = APIRouter(prefix="/dispatches", tags=["dispatches"])


class CreateDispatchRequest(BaseModel):
    warehouse_id: UUID
    product_id: UUID
    customer_id: UUID
    quantity: Decimal
    unit: str
    unit_price: Decimal
    currency: str
    driver_name: str
    vehicle_ref: str


class ConfirmDeliveryRequest(BaseModel):
    confirmed_quantity: Decimal
    confirmed_by: str


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_key)])
async def create_dispatch(body: CreateDispatchRequest, bus=Depends(get_bus)):
    try:
        results = await bus.handle(
            commands.CreateDispatch(
                body.warehouse_id, body.product_id, body.customer_id,
                body.quantity, body.unit, body.unit_price, body.currency,
                body.driver_name, body.vehicle_ref,
            )
        )
    except handlers.WarehouseNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found")
    except handlers.ProductNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    except handlers.CustomerNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    d = results[0]
    return {"id": str(d.id), "status": d.status.value}


@router.patch("/{dispatch_id}/transit", dependencies=[Depends(require_api_key)])
async def mark_in_transit(dispatch_id: UUID, bus=Depends(get_bus)):
    try:
        await bus.handle(commands.MarkInTransit(dispatch_id))
    except handlers.DispatchNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispatch not found")
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return {"status": "in_transit"}


@router.patch("/{dispatch_id}/delivery", dependencies=[Depends(require_api_key)])
async def confirm_delivery(dispatch_id: UUID, body: ConfirmDeliveryRequest, bus=Depends(get_bus)):
    try:
        await bus.handle(commands.ConfirmDelivery(dispatch_id, body.confirmed_quantity, body.confirmed_by))
    except handlers.DispatchNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispatch not found")
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return {"status": "delivered"}
