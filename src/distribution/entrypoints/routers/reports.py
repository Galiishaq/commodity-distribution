from uuid import UUID

from fastapi import APIRouter, Depends, Query

from distribution.adapters import views
from distribution.entrypoints.dependencies import get_session, require_api_key

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/stock-levels/{warehouse_id}", dependencies=[Depends(require_api_key)])
async def stock_levels(warehouse_id: UUID, session=Depends(get_session)):
    return await views.stock_levels(session, warehouse_id)


@router.get("/aged-receivables", dependencies=[Depends(require_api_key)])
async def aged_receivables(session=Depends(get_session)):
    return await views.aged_receivables(session)


@router.get("/dispatch-volume", dependencies=[Depends(require_api_key)])
async def dispatch_volume(
    session=Depends(get_session),
    warehouse_id: UUID | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
):
    return await views.dispatch_volume(session, warehouse_id, start_date, end_date)


@router.get("/low-stock", dependencies=[Depends(require_api_key)])
async def low_stock_alerts(
    session=Depends(get_session),
    warehouse_id: UUID | None = Query(default=None),
):
    return await views.low_stock_alerts(session, warehouse_id)
