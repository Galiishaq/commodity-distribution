"""
Read-side views: raw SQL queries returning dicts. These bypass the ORM and
the unit of work — callers pass an AsyncSession directly.
"""
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def stock_levels(session: AsyncSession, warehouse_id: UUID) -> list[dict]:
    """Running stock balance per product in a warehouse, using a window function over the ledger."""
    sql = text("""
        WITH ledger AS (
            SELECT
                product_id,
                CASE
                    WHEN entry_type = 'receipt'    THEN  quantity
                    WHEN entry_type = 'dispatch'   THEN -quantity
                    WHEN entry_type = 'adjustment' THEN  quantity
                END AS signed_qty,
                unit,
                created_at
            FROM stock_ledger
            WHERE warehouse_id = :warehouse_id
        )
        SELECT
            product_id,
            unit,
            SUM(signed_qty) OVER (
                PARTITION BY product_id, unit
                ORDER BY created_at
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            )                AS running_balance,
            MAX(created_at)  AS last_updated
        FROM ledger
        ORDER BY product_id, created_at DESC
    """)
    rows = await session.execute(sql, {"warehouse_id": str(warehouse_id)})
    results = {}
    for row in rows:
        key = str(row.product_id)
        if key not in results:
            results[key] = {
                "product_id": key,
                "unit": row.unit,
                "balance": float(row.running_balance),
                "last_updated": str(row.last_updated),
            }
    return list(results.values())


async def aged_receivables(session: AsyncSession) -> list[dict]:
    """Outstanding invoices bucketed by days overdue: current, 1-30, 31-60, 61-90, 90+."""
    sql = text("""
        WITH aged AS (
            SELECT
                id,
                customer_id,
                dispatch_id,
                total_amount,
                currency,
                amount_paid,
                (total_amount - amount_paid) AS outstanding,
                due_date,
                status,
                CAST(
                    (julianday('now') - julianday(due_date))
                AS INTEGER) AS days_overdue
            FROM invoices
            WHERE status NOT IN ('paid')
        )
        SELECT
            id,
            customer_id,
            dispatch_id,
            total_amount,
            currency,
            amount_paid,
            outstanding,
            due_date,
            status,
            days_overdue,
            CASE
                WHEN days_overdue <= 0  THEN 'current'
                WHEN days_overdue <= 30 THEN '1_to_30'
                WHEN days_overdue <= 60 THEN '31_to_60'
                WHEN days_overdue <= 90 THEN '61_to_90'
                ELSE                        'over_90'
            END AS aging_bucket
        FROM aged
        ORDER BY days_overdue DESC
    """)
    rows = await session.execute(sql)
    return [dict(row._mapping) for row in rows]
