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
