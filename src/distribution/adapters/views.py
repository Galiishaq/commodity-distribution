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
            MAX(created_at) OVER (PARTITION BY product_id, unit) AS last_updated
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


async def dispatch_volume(
    session: AsyncSession,
    warehouse_id: UUID | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    """Daily dispatch volumes (quantity and value) with optional warehouse + date filters."""
    filters = ["status = 'delivered'"]
    params: dict = {}
    if warehouse_id:
        filters.append("warehouse_id = :warehouse_id")
        params["warehouse_id"] = str(warehouse_id)
    if start_date:
        filters.append("DATE(delivered_at) >= :start_date")
        params["start_date"] = start_date
    if end_date:
        filters.append("DATE(delivered_at) <= :end_date")
        params["end_date"] = end_date

    where = " AND ".join(filters)
    sql = text(f"""
        SELECT
            DATE(delivered_at)         AS delivery_date,
            warehouse_id,
            product_id,
            SUM(quantity)              AS total_quantity,
            unit,
            SUM(quantity * unit_price) AS total_value,
            currency,
            COUNT(*)                   AS dispatch_count
        FROM dispatches
        WHERE {where}
        GROUP BY DATE(delivered_at), warehouse_id, product_id, unit, currency
        ORDER BY delivery_date DESC
    """)
    rows = await session.execute(sql, params)
    return [dict(row._mapping) for row in rows]


async def low_stock_alerts(session: AsyncSession, warehouse_id: UUID | None = None) -> list[dict]:
    """Products whose current stock balance is below the product's low_stock_threshold."""
    wh_filter = "AND sl.warehouse_id = :warehouse_id" if warehouse_id else ""
    params: dict = {}
    if warehouse_id:
        params["warehouse_id"] = str(warehouse_id)

    sql = text(f"""
        WITH current_stock AS (
            SELECT
                warehouse_id,
                product_id,
                unit,
                SUM(
                    CASE
                        WHEN entry_type = 'receipt'    THEN  quantity
                        WHEN entry_type = 'dispatch'   THEN -quantity
                        WHEN entry_type = 'adjustment' THEN  quantity
                    END
                ) AS balance
            FROM stock_ledger sl
            WHERE 1=1 {wh_filter}
            GROUP BY warehouse_id, product_id, unit
        )
        SELECT
            cs.warehouse_id,
            cs.product_id,
            p.name            AS product_name,
            p.sku,
            cs.balance        AS current_stock,
            cs.unit,
            p.low_stock_threshold
        FROM current_stock cs
        JOIN products p ON p.id = cs.product_id
        WHERE cs.balance < p.low_stock_threshold
        ORDER BY cs.balance ASC
    """)
    rows = await session.execute(sql, params)
    return [dict(row._mapping) for row in rows]


async def invoice_with_payments(session: AsyncSession, invoice_id: UUID) -> dict | None:
    """Invoice header plus a list of all associated payments."""
    inv_sql = text("""
        SELECT
            id, dispatch_id, customer_id, total_amount, currency,
            amount_paid, status, due_date, created_at
        FROM invoices
        WHERE id = :invoice_id
    """)
    row = (await session.execute(inv_sql, {"invoice_id": str(invoice_id)})).first()
    if row is None:
        return None

    result = dict(row._mapping)

    pay_sql = text("""
        SELECT id, amount, currency, payment_reference, recorded_at
        FROM invoice_payments
        WHERE invoice_id = :invoice_id
        ORDER BY recorded_at
    """)
    payments = await session.execute(pay_sql, {"invoice_id": str(invoice_id)})
    result["payments"] = [dict(p._mapping) for p in payments]
    return result
