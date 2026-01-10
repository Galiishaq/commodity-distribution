from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr

from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, require_api_key

router = APIRouter(prefix="/customers", tags=["customers"])


class RegisterCustomerRequest(BaseModel):
    name: str
    email: EmailStr
    phone: str
    region: str
    credit_limit: Decimal
    currency: str = "GHS"


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_key)])
async def register_customer(body: RegisterCustomerRequest, bus=Depends(get_bus)):
    try:
        results = await bus.handle(
            commands.RegisterCustomer(
                body.name, body.email, body.phone, body.region,
                body.credit_limit, body.currency,
            )
        )
    except handlers.DuplicateEmail:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    c = results[0]
    return {"id": str(c.id), "name": c.name, "email": c.email, "region": c.region}
