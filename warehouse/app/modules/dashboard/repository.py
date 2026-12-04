import uuid
from zoneinfo import ZoneInfo
from datetime import date, datetime, timedelta, UTC
from decimal import Decimal
from typing import List, Any

from sqlalchemy import select, func, and_, or_, Date, case, literal, Numeric
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory import StockQuant, StockTransaction, StockMove
from app.models.logistics import DispatchOrder
from app.models.invoicing import Invoice
from app.models.jobwork import JobWorkOrder, JobWorkOrderLine, JobWorkReceipt, JobWorkReceiptLine
from app.models.warehouse import Warehouse
from app.models.rings import RingsDocument
from app.core.constants import RingsDocumentStatus, RingsDocumentType
from app.models.vendor import Vendor
from app.models.product import Product
from app.models.customer import Customer
from app.core.constants import EntityStatus, TransactionType, DispatchStatus, InvoiceStatus

class DashboardRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_operations_overview(self, company_id: uuid.UUID, days: int, scope=None) -> dict:
        movement_filters = scope.filters(RingsDocument) if scope else ()
        stock_filters = scope.filters(StockQuant) if scope else ()
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        start = today - timedelta(days=days - 1)
        previous_start = start - timedelta(days=days)
        inward = RingsDocumentType.INWARD.value
        outward = RingsDocumentType.OUTWARD.value
        created_day = func.cast(func.timezone("Asia/Kolkata", RingsDocument.created_at), Date)
        movement_day = case(
            (RingsDocument.document_type == inward, func.coalesce(RingsDocument.received_date, created_day)),
            else_=func.coalesce(RingsDocument.sln_challan_date, created_day),
        )
        posted = (
            RingsDocument.company_id == company_id,
            *movement_filters,
            RingsDocument.status == RingsDocumentStatus.POSTED.value,
            RingsDocument.document_type.in_((inward, outward)),
        )
        rings_movements = select(
            movement_day.label("day"), RingsDocument.document_type.label("document_type"),
            RingsDocument.gross_weight.label("weight"), RingsDocument.vendor_id,
            RingsDocument.warehouse_id, RingsDocument.customer_id,
        ).where(*posted, movement_day.between(previous_start, today))
        dispatch_filters = scope.filters(DispatchOrder) if scope else ()
        matching_challan = select(RingsDocument.id).where(
            RingsDocument.company_id == DispatchOrder.company_id,
            RingsDocument.document_type == outward,
            RingsDocument.status == RingsDocumentStatus.POSTED.value,
            or_(
                RingsDocument.document_number == DispatchOrder.dispatch_number,
                RingsDocument.sln_challan_number == DispatchOrder.dispatch_number,
            ),
        ).exists()
        dispatch_movements = select(
            DispatchOrder.dispatch_date.label("day"), literal(outward).label("document_type"),
            literal(0, type_=Numeric()).label("weight"), DispatchOrder.vendor_id,
            DispatchOrder.warehouse_id, DispatchOrder.customer_id,
        ).where(
            DispatchOrder.company_id == company_id, *dispatch_filters,
            DispatchOrder.status.in_((DispatchStatus.DISPATCHED.value, DispatchStatus.DELIVERED.value)),
            DispatchOrder.dispatch_date.between(previous_start, today),
            ~matching_challan,
        )
        movement_rows = rings_movements.union_all(dispatch_movements).cte("dashboard_movements")
        movement = movement_rows.c
        movement_query = (
            select(movement.day, movement.document_type,
                   func.count().label("count"), func.sum(movement.weight).label("weight"))
            .group_by(movement.day, movement.document_type)
        )
        movements = {(row.day, row.document_type): row for row in (await self.db.execute(movement_query)).all()}
        points = []
        for offset in range(days):
            day = start + timedelta(days=offset)
            receipt = movements.get((day, inward))
            dispatch = movements.get((day, outward))
            points.append({
                "date": day, "inward": receipt.count if receipt else 0, "outward": dispatch.count if dispatch else 0,
                "inward_kg": receipt.weight if receipt else 0, "outward_kg": dispatch.weight if dispatch else 0,
            })

        recent_query = (
            select(RingsDocument.id, RingsDocument.document_number, Vendor.name.label("supplier"),
                   RingsDocument.gross_weight, StockTransaction.transaction_number.label("grn"))
            .select_from(RingsDocument)
            .outerjoin(Vendor, and_(Vendor.id == RingsDocument.vendor_id, Vendor.company_id == company_id))
            .outerjoin(StockTransaction, and_(StockTransaction.id == RingsDocument.stock_transaction_id,
                                              StockTransaction.company_id == company_id))
            .where(*posted, RingsDocument.document_type == inward, movement_day.between(start, today))
            .order_by(movement_day.desc(), RingsDocument.created_at.desc(), RingsDocument.id)
            .limit(6)
        )

        stock = (
            select(StockQuant.product_id, func.sum(StockQuant.quantity_available).label("available"))
            .where(StockQuant.company_id == company_id, *stock_filters)
            .group_by(StockQuant.product_id)
            .subquery()
        )
        available = func.coalesce(stock.c.available, 0)
        low_stock = (
            select(Product.id, Product.sku, available.label("available"), Product.reorder_level)
            .outerjoin(stock, stock.c.product_id == Product.id)
            .where(Product.company_id == company_id, Product.status == EntityStatus.ACTIVE.value,
                   Product.reorder_level > 0, available < Product.reorder_level)
        )
        if scope and scope.restricted:
            low_stock = low_stock.where(stock.c.product_id.is_not(None))
        low_count = (await self.db.execute(select(func.count()).select_from(low_stock.subquery()))).scalar_one()
        queue = await self.db.execute(low_stock.order_by((available / Product.reorder_level), Product.sku).limit(6))

        breakdowns = {}
        for key, master, stock_key, movement_key in (
            ("suppliers", Vendor, StockQuant.vendor_id, movement.vendor_id),
            ("warehouses", Warehouse, StockQuant.warehouse_id, movement.warehouse_id),
        ):
            stock_totals = (
                select(
                    stock_key.label("id"),
                    func.sum(StockQuant.quantity_on_hand).label("on_hand"),
                    func.sum(StockQuant.quantity_available).label("available"),
                    func.sum(StockQuant.quantity_reserved).label("reserved"),
                    func.count(func.distinct(StockQuant.product_id))
                    .filter(StockQuant.quantity_on_hand > 0).label("skus"),
                )
                .where(StockQuant.company_id == company_id, *stock_filters)
                .group_by(stock_key)
                .subquery()
            )
            movement_totals = (
                select(
                    movement_key.label("id"),
                    func.count().filter(movement.document_type == inward).label("inward"),
                    func.count().filter(movement.document_type == outward).label("outward"),
                    func.sum(movement.weight)
                    .filter(movement.document_type == inward).label("inward_kg"),
                    func.sum(movement.weight)
                    .filter(movement.document_type == outward).label("outward_kg"),
                )
                .where(movement.day.between(start, today))
                .group_by(movement_key)
                .subquery()
            )
            unassigned = uuid.UUID(int=0)
            totals = stock_totals.join(
                movement_totals,
                func.coalesce(stock_totals.c.id, unassigned) == func.coalesce(movement_totals.c.id, unassigned),
                full=True,
            )
            entity_id = func.coalesce(stock_totals.c.id, movement_totals.c.id)
            breakdown_query = (
                select(
                    entity_id.label("id"), master.name.label("name"),
                    *(func.coalesce(stock_totals.c[field], 0).label(field)
                      for field in ("on_hand", "available", "reserved", "skus")),
                    *(func.coalesce(movement_totals.c[field], 0).label(field)
                      for field in ("inward", "outward", "inward_kg", "outward_kg")),
                )
                .select_from(totals.outerjoin(master, and_(master.id == entity_id, master.company_id == company_id)))
                .order_by(func.coalesce(stock_totals.c.on_hand, 0).desc(), master.name, entity_id)
            )
            breakdowns[key] = [dict(row) for row in (await self.db.execute(breakdown_query)).mappings()]

        customer_dispatches = (
            select(movement.customer_id.label("id"), Customer.name, func.count().label("dispatches"))
            .select_from(movement_rows)
            .outerjoin(Customer, and_(Customer.id == movement.customer_id, Customer.company_id == company_id))
            .where(movement.document_type == outward, movement.day.between(start, today))
            .group_by(movement.customer_id, Customer.name)
        )
        product_stock = (
            select(
                Product.id, Product.name, Product.sku,
                func.sum(StockQuant.quantity_on_hand).label("on_hand"),
                func.sum(StockQuant.quantity_available).label("available"),
                func.sum(StockQuant.quantity_reserved).label("reserved"),
            )
            .join(Product, and_(Product.id == StockQuant.product_id, Product.company_id == company_id))
            .where(StockQuant.company_id == company_id, *stock_filters)
            .group_by(Product.id, Product.name, Product.sku)
            .order_by(Product.name, Product.id)
        )
        return {
            **breakdowns,
            "products": [dict(row) for row in (await self.db.execute(product_stock)).mappings()],
            "inventory": sum(row["on_hand"] for row in breakdowns["warehouses"]),
            "points": points,
            "previous_inward": sum(row.count for (day, kind), row in movements.items() if day < start and kind == inward),
            "previous_outward": sum(row.count for (day, kind), row in movements.items() if day < start and kind == outward),
            "recent": [dict(row) for row in (await self.db.execute(recent_query)).mappings()],
            "low_count": low_count,
            "queue": [dict(row) for row in queue.mappings()],
            "customer_dispatches": [dict(row) for row in (await self.db.execute(customer_dispatches)).mappings()],
        }

    async def get_master_counts(self, company_id: uuid.UUID) -> dict:
        async def _count(model, extra=None):
            stmt = select(func.count()).select_from(model).where(model.company_id == company_id)
            if extra is not None:
                stmt = stmt.where(extra)
            return (await self.db.execute(stmt)).scalar() or 0

        from app.core.constants import EntityStatus

        return {
            "supplier_count": await _count(Vendor, Vendor.status == EntityStatus.ACTIVE.value),
            "product_count": await _count(Product, Product.status == EntityStatus.ACTIVE.value),
            "customer_count": await _count(Customer, Customer.status == EntityStatus.ACTIVE.value),
            "warehouse_count": await _count(Warehouse, Warehouse.status == EntityStatus.ACTIVE.value),
        }

    async def get_total_stock_metrics(self, company_id: uuid.UUID) -> dict:
        """Fetch total items on hand."""
        stmt = (
            select(
                func.sum(StockQuant.quantity_on_hand).label("total_qty")
            )
            .where(StockQuant.company_id == company_id)
        )
        result = await self.db.execute(stmt)
        row = result.first()
        return {
            "total_qty": row.total_qty or Decimal("0"),
            "total_value": Decimal("0") # Stock value calculation skipped as price not in Product
        }

    async def get_warehouse_stock_breakdown(self, company_id: uuid.UUID) -> List[dict]:
        stmt = (
            select(
                Warehouse.name.label("label"),
                func.sum(StockQuant.quantity_on_hand).label("value")
            )
            .join(StockQuant, Warehouse.id == StockQuant.warehouse_id)
            .where(StockQuant.company_id == company_id)
            .group_by(Warehouse.name)
        )
        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def get_vendor_stock_breakdown(self, company_id: uuid.UUID) -> List[dict]:
        stmt = (
            select(
                Vendor.name.label("label"),
                func.coalesce(func.sum(StockQuant.quantity_on_hand), 0).label("value"),
            )
            .outerjoin(
                StockQuant,
                and_(
                    StockQuant.vendor_id == Vendor.id,
                    StockQuant.company_id == company_id,
                ),
            )
            .where(Vendor.company_id == company_id, Vendor.status == EntityStatus.ACTIVE.value)
            .group_by(Vendor.name)
            .order_by(func.coalesce(func.sum(StockQuant.quantity_on_hand), 0).desc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def get_supplier_analytics(self, company_id: uuid.UUID) -> List[dict]:
        stock_stmt = (
            select(
                Vendor.id.label("supplier_id"),
                Vendor.code.label("supplier_code"),
                Vendor.name.label("supplier_name"),
                func.coalesce(func.sum(StockQuant.quantity_on_hand), 0).label("quantity_on_hand"),
                func.coalesce(func.sum(StockQuant.quantity_available), 0).label("quantity_available"),
                func.count(func.distinct(StockQuant.product_id)).label("sku_line_count"),
            )
            .outerjoin(
                StockQuant,
                and_(
                    StockQuant.vendor_id == Vendor.id,
                    StockQuant.company_id == company_id,
                ),
            )
            .where(Vendor.company_id == company_id, Vendor.status == EntityStatus.ACTIVE.value)
            .group_by(Vendor.id, Vendor.code, Vendor.name)
            .order_by(func.coalesce(func.sum(StockQuant.quantity_on_hand), 0).desc())
        )
        stock_rows = (await self.db.execute(stock_stmt)).all()

        dispatch_stmt = (
            select(DispatchOrder.vendor_id, func.count(DispatchOrder.id).label("pending_count"))
            .where(
                DispatchOrder.company_id == company_id,
                DispatchOrder.status != DispatchStatus.DISPATCHED.value,
                DispatchOrder.status != DispatchStatus.CANCELLED.value,
                DispatchOrder.vendor_id.isnot(None),
            )
            .group_by(DispatchOrder.vendor_id)
        )
        dispatch_map = {
            row.vendor_id: row.pending_count
            for row in (await self.db.execute(dispatch_stmt)).all()
        }

        total_qty = sum((row.quantity_on_hand or Decimal("0")) for row in stock_rows) or Decimal("0")

        analytics: List[dict] = []
        for row in stock_rows:
            qty = row.quantity_on_hand or Decimal("0")
            share = float((qty / total_qty) * 100) if total_qty > 0 else 0.0
            analytics.append(
                {
                    "supplier_id": row.supplier_id,
                    "supplier_code": row.supplier_code,
                    "supplier_name": row.supplier_name,
                    "quantity_on_hand": qty,
                    "quantity_available": row.quantity_available or Decimal("0"),
                    "sku_line_count": int(row.sku_line_count or 0),
                    "stock_share_percent": round(share, 2),
                    "pending_dispatch_count": int(dispatch_map.get(row.supplier_id, 0)),
                }
            )
        return analytics

    async def get_inward_trend_7d(self, company_id: uuid.UUID) -> List[dict]:
        today = date.today()
        start = today - timedelta(days=6)
        stmt = (
            select(
                func.cast(StockTransaction.confirmed_at, Date).label("day"),
                func.count(StockTransaction.id).label("inward_receipts"),
            )
            .where(
                StockTransaction.company_id == company_id,
                StockTransaction.transaction_type == TransactionType.RECEIPT.value,
                func.cast(StockTransaction.confirmed_at, Date) >= start,
                func.cast(StockTransaction.confirmed_at, Date) <= today,
            )
            .group_by(func.cast(StockTransaction.confirmed_at, Date))
            .order_by(func.cast(StockTransaction.confirmed_at, Date))
        )
        rows = {row.day: row.inward_receipts for row in (await self.db.execute(stmt)).all()}

        points: List[dict] = []
        for offset in range(7):
            d = start + timedelta(days=offset)
            points.append(
                {
                    "date": d,
                    "day_label": d.strftime("%a"),
                    "inward_receipts": int(rows.get(d, 0)),
                }
            )
        return points

    async def get_operational_metrics(self, company_id: uuid.UUID) -> dict:
        today = date.today()
        
        inward_stmt = select(func.count(StockTransaction.id)).where(and_(
            StockTransaction.company_id == company_id,
            StockTransaction.transaction_type == TransactionType.RECEIPT.value,
            func.cast(StockTransaction.confirmed_at, Date) == today
        ))
        
        outward_stmt = select(func.count(DispatchOrder.id)).where(and_(
            DispatchOrder.company_id == company_id,
            DispatchOrder.dispatch_date == today,
            DispatchOrder.status == DispatchStatus.DISPATCHED.value
        ))
        
        pending_stmt = select(func.count(DispatchOrder.id)).where(and_(
            DispatchOrder.company_id == company_id,
            DispatchOrder.status != DispatchStatus.DISPATCHED.value,
            DispatchOrder.status != DispatchStatus.CANCELLED.value
        ))

        inward_res = await self.db.execute(inward_stmt)
        outward_res = await self.db.execute(outward_stmt)
        pending_res = await self.db.execute(pending_stmt)
        
        return {
            "todays_inward": inward_res.scalar() or 0,
            "todays_outward": outward_res.scalar() or 0,
            "pending_dispatch": pending_res.scalar() or 0
        }

    async def get_financial_metrics(self, company_id: uuid.UUID) -> dict:
        today = date.today()
        first_day_of_month = today.replace(day=1)
        
        revenue_stmt = select(func.sum(Invoice.total_amount)).where(and_(
            Invoice.company_id == company_id,
            Invoice.status == InvoiceStatus.POSTED.value,
            Invoice.invoice_date >= first_day_of_month
        ))
        
        pending_stmt = select(func.sum(Invoice.balance_amount)).where(and_(
            Invoice.company_id == company_id,
            or_(
                Invoice.status == InvoiceStatus.DRAFT.value,
                Invoice.status == InvoiceStatus.PARTIALLY_PAID.value
            )
        ))
        
        rev_res = await self.db.execute(revenue_stmt)
        pend_res = await self.db.execute(pending_stmt)
        
        return {
            "revenue_mtd": rev_res.scalar() or Decimal("0"),
            "pending_amount": pend_res.scalar() or Decimal("0")
        }

    async def get_stock_age_buckets(self, company_id: uuid.UUID) -> List[dict]:
        from app.modules.inventory.stock_age import compute_stock_age

        stmt = select(StockQuant.last_movement_at).where(
            StockQuant.company_id == company_id,
            StockQuant.quantity_on_hand > 0,
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        counts = {"STOCK_OK": 0, "AGING": 0, "OVERDUE": 0, "UNKNOWN": 0}
        for moved_at in rows:
            _, _, status = compute_stock_age(moved_at)
            counts[status] = counts.get(status, 0) + 1

        return [
            {
                "label": "≤ 7 days (STOCK OK)",
                "count": counts["STOCK_OK"],
                "status": "STOCK_OK",
            },
            {
                "label": "8–30 days (Aging)",
                "count": counts["AGING"],
                "status": "AGING",
            },
            {
                "label": "31+ days (Review)",
                "count": counts["OVERDUE"],
                "status": "OVERDUE",
            },
            {
                "label": "No movement date",
                "count": counts["UNKNOWN"],
                "status": "UNKNOWN",
            },
        ]

    async def get_alert_metrics(self, company_id: uuid.UUID) -> List[dict]:
        # Use Product.reorder_level
        stmt = (
            select(func.count(StockQuant.id))
            .join(Product, StockQuant.product_id == Product.id)
            .where(and_(
                StockQuant.company_id == company_id,
                StockQuant.quantity_available < Product.reorder_level
            ))
        )
        res = await self.db.execute(stmt)
        low_stock_count = res.scalar() or 0
        
        alerts = []
        if low_stock_count > 0:
            alerts.append({
                "type": "LOW_STOCK",
                "message": f"{low_stock_count} items are below reorder levels",
                "severity": "WARNING",
                "count": low_stock_count
            })
            
        return alerts

    async def get_job_work_balance_total(self, company_id: uuid.UUID) -> Decimal:
        stmt = (
            select(func.sum(JobWorkOrderLine.issued_qty))
            .join(JobWorkOrder, JobWorkOrderLine.job_work_order_id == JobWorkOrder.id)
            .where(JobWorkOrder.company_id == company_id)
        )
        issued_res = await self.db.execute(stmt)
        total_issued = issued_res.scalar() or Decimal("0")
        
        receipt_stmt = (
            select(func.sum(JobWorkReceiptLine.received_qty + JobWorkReceiptLine.wastage_qty + JobWorkReceiptLine.scrap_qty))
            .join(JobWorkReceipt, JobWorkReceiptLine.job_work_receipt_id == JobWorkReceipt.id)
            .where(JobWorkReceipt.company_id == company_id)
        )
        receipt_res = await self.db.execute(receipt_stmt)
        total_received = receipt_res.scalar() or Decimal("0")
        
        return total_issued - total_received
