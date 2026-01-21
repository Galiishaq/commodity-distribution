from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from distribution.adapters import views
from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, get_session, require_api_key

router = APIRouter(prefix="/invoices", tags=["invoices"])


class RecordPaymentRequest(BaseModel):
    amount: Decimal
    payment_reference: str


@router.get("/{invoice_id}", dependencies=[Depends(require_api_key)])
async def get_invoice(invoice_id: UUID, session=Depends(get_session)):
    result = await views.invoice_with_payments(session, invoice_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return result


@router.post("/{invoice_id}/payments", dependencies=[Depends(require_api_key)])
async def record_payment(invoice_id: UUID, body: RecordPaymentRequest, bus=Depends(get_bus)):
    try:
        await bus.handle(commands.RecordPayment(invoice_id, body.amount, body.payment_reference))
    except handlers.InvoiceNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return {"status": "ok"}
