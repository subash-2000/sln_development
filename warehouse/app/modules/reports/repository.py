import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, List, Sequence
from zoneinfo import ZoneInfo

from sqlalchemy import select, func, and_, or_, desc, Date, String, Numeric, case, cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.inventory import StockQuant, StockLedger, StockMove, StockTransaction
from app.models.product import Product, ProductCategory, UOM
from app.models.warehouse import Warehouse, Location
from app.models.vendor import Vendor
from app.models.jobwork import JobWorkOrder, JobWorkOrderLine, JobWorkReceipt, JobWorkReceiptLine
from app.modules.reports.schemas import InventoryReportFilter, JobWorkReportFilter

class ReportingRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def resolve_period_dates(filters: InventoryReportFilter | None) -> tuple[date | None, date | None]:
        """Resolve effective (date_from, date_to) from explicit dates or analysis period."""
        if not filters:
            return None, None
        date_from = getattr(filters, "date_from", None)
        date_to = getattr(filters, "date_to", None)
        if date_from is not None or date_to is not None:
            return date_from, date_to
        period = (getattr(filters, "period", None) or "").strip().upper()
        if not period or period in {"ALL", "CUSTOM"}:
            return None, None
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        if period == "DAILY":
            return today, today
        if period == "WEEKLY":
            return today - timedelta(days=today.weekday()), today
        if period == "MONTHLY":
            return today.replace(day=1), today
        if period == "YEARLY":
            return today.replace(month=1, day=1), today
        return None, None

    @staticmethod
    def _ledger_as_of_subquery(company_id: uuid.UUID | None, date_to: date):
        ledger_date = cast(func.timezone("Asia/Kolkata", StockLedger.posting_date), Date)
        stmt = select(
            StockLedger.company_id.label("company_id"),
            StockLedger.warehouse_id.label("warehouse_id"),
            StockLedger.location_id.label("location_id"),
            StockLedger.product_id.label("product_id"),
            StockLedger.vendor_id.label("vendor_id"),
            StockLedger.batch_number.label("batch_number"),
            func.coalesce(func.sum(StockLedger.quantity_delta), 0).label("as_of_on_hand"),
        ).where(ledger_date <= date_to)
        if company_id:
            stmt = stmt.where(StockLedger.company_id == company_id)
        return stmt.group_by(
            StockLedger.company_id,
            StockLedger.warehouse_id,
            StockLedger.location_id,
            StockLedger.product_id,
            StockLedger.vendor_id,
            StockLedger.batch_number,
        ).subquery()

    @staticmethod
    def _apply_current_stock_filters(stmt, company_id: uuid.UUID | None, filters: InventoryReportFilter):
        if company_id:
            stmt = stmt.where(StockQuant.company_id == company_id)
        if filters.warehouse_id:
            stmt = stmt.where(StockQuant.warehouse_id == filters.warehouse_id)
        if filters.location_id:
            stmt = stmt.where(StockQuant.location_id == filters.location_id)
        if filters.product_id:
            stmt = stmt.where(StockQuant.product_id == filters.product_id)
        if filters.vendor_id:
            stmt = stmt.where(StockQuant.vendor_id == filters.vendor_id)
        if filters.category_id:
            stmt = stmt.where(Product.category_id == filters.category_id)
        if getattr(filters, "vendor_name", None):
            stmt = stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            stmt = stmt.where(
                or_(
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                    Vendor.name.ilike(search_pat),
                    Warehouse.name.ilike(search_pat),
                    Location.name.ilike(search_pat),
                    StockQuant.batch_number.ilike(search_pat),
                )
            )
        return stmt

    async def get_current_stock_report(
        self, 
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        skip: int = 0,
        limit: int = 100
    ) -> Sequence[StockQuant]:
        """Fetch current or historical as-of stock quants with related entity names."""
        _, date_to = self.resolve_period_dates(filters)

        if date_to is not None:
            ledger_sub = self._ledger_as_of_subquery(company_id, date_to)
            stmt = (
                select(StockQuant, ledger_sub.c.as_of_on_hand)
                .join(
                    ledger_sub,
                    and_(
                        StockQuant.company_id == ledger_sub.c.company_id,
                        StockQuant.warehouse_id == ledger_sub.c.warehouse_id,
                        StockQuant.location_id == ledger_sub.c.location_id,
                        StockQuant.product_id == ledger_sub.c.product_id,
                        StockQuant.vendor_id.is_not_distinct_from(ledger_sub.c.vendor_id),
                        StockQuant.batch_number.is_not_distinct_from(ledger_sub.c.batch_number),
                    ),
                )
                .join(Product, StockQuant.product_id == Product.id)
                .join(UOM, Product.uom_id == UOM.id)
                .join(Warehouse, StockQuant.warehouse_id == Warehouse.id)
                .join(Location, StockQuant.location_id == Location.id)
                .outerjoin(Vendor, StockQuant.vendor_id == Vendor.id)
                .outerjoin(ProductCategory, Product.category_id == ProductCategory.id)
                .where(ledger_sub.c.as_of_on_hand > 0)
            )
            stmt = self._apply_current_stock_filters(stmt, company_id, filters)
            stmt = stmt.order_by(Product.sku, Warehouse.code, Location.code).offset(skip).limit(limit)
            rows = (await self.db.execute(stmt)).all()
            quants: list[StockQuant] = []
            for quant, as_of_bal in rows:
                quant._as_of_on_hand = Decimal(as_of_bal or 0)
                quants.append(quant)
            return quants

        stmt = (
            select(StockQuant)
            .join(Product, StockQuant.product_id == Product.id)
            .join(UOM, Product.uom_id == UOM.id)
            .join(Warehouse, StockQuant.warehouse_id == Warehouse.id)
            .join(Location, StockQuant.location_id == Location.id)
            .outerjoin(Vendor, StockQuant.vendor_id == Vendor.id)
            .outerjoin(ProductCategory, Product.category_id == ProductCategory.id)
            .where(StockQuant.quantity_on_hand > 0)
        )
        stmt = self._apply_current_stock_filters(stmt, company_id, filters)
        stmt = stmt.order_by(Product.sku, Warehouse.code, Location.code).offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def count_current_stock_report(
        self, 
        company_id: uuid.UUID,
        filters: InventoryReportFilter
    ) -> int:
        _, date_to = self.resolve_period_dates(filters)
        if date_to is not None:
            ledger_sub = self._ledger_as_of_subquery(company_id, date_to)
            stmt = (
                select(func.count(StockQuant.id))
                .join(
                    ledger_sub,
                    and_(
                        StockQuant.company_id == ledger_sub.c.company_id,
                        StockQuant.warehouse_id == ledger_sub.c.warehouse_id,
                        StockQuant.location_id == ledger_sub.c.location_id,
                        StockQuant.product_id == ledger_sub.c.product_id,
                        StockQuant.vendor_id.is_not_distinct_from(ledger_sub.c.vendor_id),
                        StockQuant.batch_number.is_not_distinct_from(ledger_sub.c.batch_number),
                    ),
                )
                .join(Product, StockQuant.product_id == Product.id)
                .join(Warehouse, StockQuant.warehouse_id == Warehouse.id)
                .join(Location, StockQuant.location_id == Location.id)
                .outerjoin(Vendor, StockQuant.vendor_id == Vendor.id)
                .where(ledger_sub.c.as_of_on_hand > 0)
            )
            stmt = self._apply_current_stock_filters(stmt, company_id, filters)
            result = await self.db.execute(stmt)
            return result.scalar_one()

        stmt = (
            select(func.count(StockQuant.id))
            .join(Product, StockQuant.product_id == Product.id)
            .join(Warehouse, StockQuant.warehouse_id == Warehouse.id)
            .join(Location, StockQuant.location_id == Location.id)
            .outerjoin(Vendor, StockQuant.vendor_id == Vendor.id)
            .where(StockQuant.quantity_on_hand > 0)
        )
        stmt = self._apply_current_stock_filters(stmt, company_id, filters)

        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_rings_stock_movement_totals(
        self,
        company_id: uuid.UUID,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[tuple[uuid.UUID, str], dict[str, Decimal]]:
        """Return posted Rings receipts and dispatches per product and batch within date bounds."""
        from app.models.rings import RingsDocument, RingsDocumentLine

        movement_date = case(
            (
                RingsDocument.document_type == "INWARD",
                func.coalesce(
                    RingsDocument.received_date,
                    cast(func.timezone("Asia/Kolkata", RingsDocument.created_at), Date),
                ),
            ),
            else_=func.coalesce(
                RingsDocument.sln_challan_date,
                cast(func.timezone("Asia/Kolkata", RingsDocument.created_at), Date),
            ),
        )
        conditions = [
            RingsDocument.company_id == company_id,
            RingsDocument.status == "POSTED",
            RingsDocument.document_type.in_(["INWARD", "OUTWARD"]),
        ]
        if date_from is not None:
            conditions.append(movement_date >= date_from)
        if date_to is not None:
            conditions.append(movement_date <= date_to)

        stmt = (
            select(
                RingsDocumentLine.product_id,
                RingsDocumentLine.heat_number,
                RingsDocument.document_type,
                func.sum(RingsDocumentLine.quantity).label("quantity"),
            )
            .join(RingsDocument, RingsDocument.id == RingsDocumentLine.document_id)
            .where(and_(*conditions))
            .group_by(
                RingsDocumentLine.product_id,
                RingsDocumentLine.heat_number,
                RingsDocument.document_type,
            )
        )
        result = await self.db.execute(stmt)
        totals: dict[tuple[uuid.UUID, str], dict[str, Decimal]] = {}
        for product_id, heat_number, document_type, quantity in result.all():
            batch = (heat_number or "").strip()
            values = totals.setdefault(
                (product_id, batch),
                {"received_qty": Decimal("0"), "dispatched_qty": Decimal("0")},
            )
            key = "received_qty" if document_type == "INWARD" else "dispatched_qty"
            values[key] += Decimal(quantity or 0)
        return totals

    async def get_supplier_stock_export(self, company_id, filters, stock_level="ALL"):
        from app.modules.inventory.service import InventoryService
        from app.modules.rings.service import RingsService

        inventory = InventoryService(self.db)
        rings = RingsService(self.db)
        rows = []
        offset = 0
        while True:
            page, total = await inventory.list_stock_quants(
                company_id, vendor_id=filters.vendor_id, has_stock=True,
                by_challan=True, search=filters.search, offset=offset, limit=2000,
            )
            rows.extend(row for row in page if row.vendor_id and (
                not filters.vendor_name or filters.vendor_name.casefold() in (row.vendor_name or "").casefold()
            ))
            offset += len(page)
            if not page or offset >= total:
                break

        metadata = {}
        for warehouse_id in {row.warehouse_id for row in rows}:
            for lot in await rings.list_picking_stock(company_id, warehouse_id, filters.vendor_id):
                metadata[(warehouse_id, lot.vendor_id, lot.product_id, lot.heat_number, lot.dc_number)] = lot

        result = []
        for row in rows:
            if stock_level == "AVAILABLE_ONLY" and row.quantity_available <= 0:
                continue
            if stock_level == "LOW_STOCK" and row.quantity_available > 100:
                continue
            key = (row.warehouse_id, row.vendor_id, row.product_id, (row.batch_number or "").strip(), row.challan_number)
            lot = metadata.get(key)
            result.append({
                **row.model_dump(),
                "product_code": row.sku,
                "challan_date": lot.dc_date if lot else None,
                "received_date": lot.received_date if lot else None,
                "lr_number": lot.lr_number if lot else None,
                "lr_date": lot.lr_date if lot else None,
                "transporter_name": lot.transporter_name if lot else None,
                "rate": lot.unit_rate if lot else None,
                "total_boxes": lot.total_boxes if lot and lot.total_boxes and row.quantity_on_hand == lot.inward_quantity else None,
                "box_qty_text": lot.box_qty_text if lot and row.quantity_on_hand == lot.inward_quantity else None,
                "pallet_count": lot.pallet_count if lot and lot.pallet_count and row.quantity_on_hand == lot.inward_quantity else None,
                "qty_per_pallet": lot.qty_per_pallet if lot and lot.pallet_count and row.quantity_on_hand == lot.inward_quantity else None,
                "pallet_qty_text": lot.pallet_qty_text if lot and lot.pallet_count and row.quantity_on_hand == lot.inward_quantity else None,
                "remarks": lot.remarks if lot else None,
            })
        return sorted(result, key=lambda row: (row["vendor_name"] or "", row["sku"] or "", row["challan_number"] or ""))

    async def get_vendor_stock_report(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """
        Fetch vendor-wise stock summary.
        """
        stmt = (
            select(
                Vendor.name.label("vendor_name"),
                Product.sku.label("product_code"),
                Product.name.label("product_name"),
                UOM.code.label("uom_code"),
                func.sum(StockQuant.quantity_on_hand).label("quantity_on_hand"),
                func.sum(StockQuant.quantity_reserved).label("quantity_reserved"),
                func.sum(StockQuant.quantity_available).label("quantity_available")
            )
            .join(StockQuant, Vendor.id == StockQuant.vendor_id)
            .join(Product, StockQuant.product_id == Product.id)
            .join(UOM, Product.uom_id == UOM.id)
            # company filter

            .group_by(Vendor.name, Product.sku, Product.name, UOM.code)
        )

        if company_id:
            stmt = stmt.where(StockQuant.company_id == company_id)
        if filters.vendor_id:
            stmt = stmt.where(Vendor.id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            stmt = stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            stmt = stmt.where(
                or_(
                    Vendor.name.ilike(search_pat),
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                )
            )
        if filters.product_id:
            stmt = stmt.where(Product.id == filters.product_id)
        if company_id:
            stmt = stmt.where(StockQuant.company_id == company_id)
        if filters.warehouse_id:
            stmt = stmt.where(StockQuant.warehouse_id == filters.warehouse_id)

        stmt = stmt.order_by(Vendor.name, Product.sku)
        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_vendor_stock_report(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter
    ) -> int:
        # For simplicity, using a subquery to count grouped rows
        inner_stmt = (
            select(Vendor.id)
            .join(StockQuant, Vendor.id == StockQuant.vendor_id)
            .join(Product, StockQuant.product_id == Product.id)
            # company filter

            .group_by(Vendor.id, Product.id)
        )
        
        if company_id:
            inner_stmt = inner_stmt.where(StockQuant.company_id == company_id)
        if filters.vendor_id:
            inner_stmt = inner_stmt.where(Vendor.id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            inner_stmt = inner_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            inner_stmt = inner_stmt.where(
                or_(
                    Vendor.name.ilike(search_pat),
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                )
            )
        if filters.product_id:
            inner_stmt = inner_stmt.where(Product.id == filters.product_id)
        if filters.warehouse_id:
            inner_stmt = inner_stmt.where(StockQuant.warehouse_id == filters.warehouse_id)

        stmt = select(func.count()).select_from(inner_stmt.subquery())
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_job_work_register(
        self,
        company_id: uuid.UUID,
        filters: JobWorkReportFilter,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """
        Fetch Job Work orders with calculated balances.
        This is a complex join as JW orders can have multiple lines and receipts.
        """
        # We'll return a list of dictionaries with flattened data
        stmt = (
            select(
                JobWorkOrder.job_work_number,
                JobWorkOrder.issue_date,
                Vendor.name.label("vendor_name"),
                Product.name.label("product_name"),
                UOM.code.label("uom_code"),
                JobWorkOrderLine.ordered_qty,
                JobWorkOrderLine.issued_qty,
                # Sum of received quantity from all completion receipts for this order/product
                func.coalesce(
                    select(func.sum(JobWorkReceiptLine.received_qty))
                    .join(JobWorkReceipt, JobWorkReceiptLine.job_work_receipt_id == JobWorkReceipt.id)
                    .where(and_(
                        JobWorkReceipt.job_work_order_id == JobWorkOrder.id,
                        JobWorkReceiptLine.product_id == JobWorkOrderLine.product_id
                    )).scalar_subquery(),
                    0
                ).label("received_qty"),
                func.coalesce(
                    select(func.sum(JobWorkReceiptLine.wastage_qty))
                    .join(JobWorkReceipt, JobWorkReceiptLine.job_work_receipt_id == JobWorkReceipt.id)
                    .where(and_(
                        JobWorkReceipt.job_work_order_id == JobWorkOrder.id,
                        JobWorkReceiptLine.product_id == JobWorkOrderLine.product_id
                    )).scalar_subquery(),
                    0
                ).label("wastage_qty"),
                func.coalesce(
                    select(func.sum(JobWorkReceiptLine.scrap_qty))
                    .join(JobWorkReceipt, JobWorkReceiptLine.job_work_receipt_id == JobWorkReceipt.id)
                    .where(and_(
                        JobWorkReceipt.job_work_order_id == JobWorkOrder.id,
                        JobWorkReceiptLine.product_id == JobWorkOrderLine.product_id
                    )).scalar_subquery(),
                    0
                ).label("scrap_qty"),
                JobWorkOrder.status
            )
            .join(JobWorkOrderLine, JobWorkOrder.id == JobWorkOrderLine.job_work_order_id)
            .join(Vendor, JobWorkOrder.vendor_id == Vendor.id)
            .join(Product, JobWorkOrderLine.product_id == Product.id)
            .join(UOM, JobWorkOrderLine.uom_id == UOM.id)
            
        )

        if company_id:
            stmt = stmt.where(JobWorkOrder.company_id == company_id)
        if company_id:
            stmt = stmt.where(JobWorkOrder.company_id == company_id)
        if filters.vendor_id:
            stmt = stmt.where(JobWorkOrder.vendor_id == filters.vendor_id)
        if filters.status:
            stmt = stmt.where(JobWorkOrder.status == filters.status)
        if filters.date_from:
            stmt = stmt.where(JobWorkOrder.issue_date >= filters.date_from)
        if filters.date_to:
            stmt = stmt.where(JobWorkOrder.issue_date <= filters.date_to)

        stmt = stmt.order_by(desc(JobWorkOrder.issue_date), JobWorkOrder.job_work_number)
        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_job_work_register(
        self,
        company_id: uuid.UUID,
        filters: JobWorkReportFilter
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(JobWorkOrder)
            .join(JobWorkOrderLine, JobWorkOrder.id == JobWorkOrderLine.job_work_order_id)
            
        )

        if company_id:
            stmt = stmt.where(JobWorkOrder.company_id == company_id)
        if company_id:
            stmt = stmt.where(JobWorkOrder.company_id == company_id)
        if filters.vendor_id:
            stmt = stmt.where(JobWorkOrder.vendor_id == filters.vendor_id)
        if filters.status:
            stmt = stmt.where(JobWorkOrder.status == filters.status)
        if filters.date_from:
            stmt = stmt.where(JobWorkOrder.issue_date >= filters.date_from)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_sales_report(
        self,
        company_id: uuid.UUID,
        filters: Any,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """
        Fetch Sales Report (Invoices).
        """
        from app.models.invoicing import Invoice
        from app.models.customer import Customer

        stmt = (
            select(
                Invoice.invoice_number,
                Invoice.invoice_date,
                Customer.name.label("customer_name"),
                Invoice.subtotal_amount.label("taxable_value"),
                Invoice.cgst_amount,
                Invoice.sgst_amount,
                Invoice.igst_amount,
                Invoice.total_amount,
                Invoice.status
            )
            .join(Customer, Invoice.customer_id == Customer.id)
            
        )

        if company_id:
            stmt = stmt.where(Invoice.company_id == company_id)
        if filters.customer_id:
            stmt = stmt.where(Customer.id == filters.customer_id)
        if filters.status:
            stmt = stmt.where(Invoice.status == filters.status)
        if filters.date_from:
            stmt = stmt.where(Invoice.invoice_date >= filters.date_from)
        if filters.date_to:
            stmt = stmt.where(Invoice.invoice_date <= filters.date_to)

        stmt = stmt.order_by(desc(Invoice.invoice_date), Invoice.invoice_number)
        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_sales_report(
        self,
        company_id: uuid.UUID,
        filters: Any
    ) -> int:
        from app.models.invoicing import Invoice
        stmt = select(func.count(Invoice.id))

        if company_id:
            stmt = stmt.where(Invoice.company_id == company_id)
        if filters.customer_id:
            stmt = stmt.where(Invoice.customer_id == filters.customer_id)
        if filters.status:
            stmt = stmt.where(Invoice.status == filters.status)
        if filters.date_from:
            stmt = stmt.where(Invoice.invoice_date >= filters.date_from)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_inward_summary(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """Fetch Inward Summary (Stock Receipts)."""
        from app.core.constants import TransactionType
        from app.models.rings import RingsDocument, RingsDocumentLine

        net_weight = StockMove.quantity * func.coalesce(RingsDocumentLine.per_ring_weight, 0)
        stmt = (
            select(
                StockTransaction.transaction_number,
                RingsDocument.document_number.label("inward_number"),
                func.cast(StockTransaction.confirmed_at, Date).label("confirmed_at"),
                Vendor.name.label("vendor_name"),
                Product.sku.label("product_code"),
                Product.name.label("product_name"),
                UOM.code.label("uom_code"),
                StockMove.quantity,
                StockTransaction.status,
                func.coalesce(
                    RingsDocumentLine.source_document_number,
                    RingsDocument.supplier_document_number,
                    StockTransaction.reference_document_number,
                ).label("challan_number"),
                func.coalesce(
                    RingsDocumentLine.source_document_date,
                    RingsDocument.supplier_document_date,
                ).label("challan_date"),
                RingsDocumentLine.reference_number.label("reference_number"),
                func.coalesce(
                    RingsDocumentLine.reference_date,
                    RingsDocument.reference_date,
                ).label("reference_date"),
                func.coalesce(
                    RingsDocumentLine.received_date,
                    RingsDocument.received_date,
                    func.cast(StockTransaction.confirmed_at, Date),
                ).label("received_date"),
                func.coalesce(RingsDocumentLine.pallet_count, 0).label("total_pallets"),
                func.coalesce(RingsDocumentLine.qty_per_pallet, 0).label("qty_per_pallet"),
                func.coalesce(RingsDocumentLine.box_count, 0).label("total_boxes"),
                func.coalesce(RingsDocumentLine.qty_per_box, 0).label("qty_per_box"),
                func.coalesce(RingsDocumentLine.per_ring_weight, 0).label("ring_weight"),
                func.coalesce(net_weight, 0).label("net_weight"),
                func.coalesce(RingsDocumentLine.packing_weight, 0).label("packing_weight"),
                (
                    func.coalesce(net_weight, 0)
                    + func.coalesce(RingsDocumentLine.packing_weight, 0)
                ).label("gross_weight"),
                RingsDocumentLine.remarks.label("remark"),
                func.coalesce(
                    RingsDocumentLine.transporter_name,
                    RingsDocument.transporter_name,
                ).label("transporter_name"),
                func.coalesce(RingsDocumentLine.lr_number, RingsDocument.lr_number).label("lr_number"),
                func.coalesce(RingsDocumentLine.lr_date, RingsDocument.lr_date).label("lr_date"),
                func.coalesce(
                    RingsDocumentLine.vehicle_number,
                    RingsDocument.vehicle_number,
                ).label("vehicle_number"),
                RingsDocument.po_number.label("po_number"),
                func.coalesce(RingsDocumentLine.unit_rate, StockMove.unit_cost, 0).label("rate"),
            )
            .join(StockMove, StockTransaction.id == StockMove.transaction_id)
            .join(Product, StockMove.product_id == Product.id)
            .join(UOM, StockMove.uom_id == UOM.id)
            .outerjoin(Vendor, StockTransaction.partner_vendor_id == Vendor.id)
            .outerjoin(
                RingsDocument,
                RingsDocument.stock_transaction_id == StockTransaction.id,
            )
            .outerjoin(
                RingsDocumentLine,
                and_(
                    RingsDocumentLine.document_id == RingsDocument.id,
                    RingsDocumentLine.product_id == StockMove.product_id,
                    RingsDocumentLine.heat_number == StockMove.batch_number,
                ),
            )
            
            .where(StockTransaction.transaction_type == TransactionType.RECEIPT.value)
            .where(
                or_(
                    RingsDocument.status == "POSTED",
                    ~StockTransaction.remarks.ilike("Rings % inward RIN-%"),
                )
            )
        )

        if company_id:
            stmt = stmt.where(StockTransaction.company_id == company_id)
        if company_id:
            stmt = stmt.where(StockTransaction.company_id == company_id)
        if filters.vendor_id:
            stmt = stmt.where(StockTransaction.partner_vendor_id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            stmt = stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            stmt = stmt.where(
                or_(
                    StockTransaction.transaction_number.ilike(search_pat),
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                    Vendor.name.ilike(search_pat),
                )
            )
        if filters.product_id:
            stmt = stmt.where(StockMove.product_id == filters.product_id)
        if filters.date_from:
            stmt = stmt.where(func.cast(StockTransaction.confirmed_at, Date) >= filters.date_from)
        if filters.date_to:
            stmt = stmt.where(func.cast(StockTransaction.confirmed_at, Date) <= filters.date_to)

        stmt = stmt.order_by(
            StockTransaction.confirmed_at.desc(),
            RingsDocument.document_number.asc(),
            Product.sku.asc(),
        )
        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_inward_summary(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter
    ) -> int:
        from app.core.constants import TransactionType
        from app.models.rings import RingsDocument
        stmt = (
            select(func.count())
            .select_from(StockTransaction)
            .join(StockMove, StockTransaction.id == StockMove.transaction_id)
            .join(Product, StockMove.product_id == Product.id)
            .outerjoin(Vendor, StockTransaction.partner_vendor_id == Vendor.id)
            .outerjoin(RingsDocument, RingsDocument.stock_transaction_id == StockTransaction.id)
            
            .where(StockTransaction.transaction_type == TransactionType.RECEIPT.value)
            .where(
                or_(
                    RingsDocument.status == "POSTED",
                    ~StockTransaction.remarks.ilike("Rings % inward RIN-%"),
                )
            )
        )

        if company_id:
            stmt = stmt.where(StockTransaction.company_id == company_id)
        if company_id:
            stmt = stmt.where(StockTransaction.company_id == company_id)
        if filters.vendor_id:
            stmt = stmt.where(StockTransaction.partner_vendor_id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            stmt = stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            stmt = stmt.where(
                or_(
                    StockTransaction.transaction_number.ilike(search_pat),
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                    Vendor.name.ilike(search_pat),
                )
            )
        if filters.product_id:
            stmt = stmt.where(StockMove.product_id == filters.product_id)
        if filters.date_from:
            stmt = stmt.where(func.cast(StockTransaction.confirmed_at, Date) >= filters.date_from)
        if filters.date_to:
            stmt = stmt.where(func.cast(StockTransaction.confirmed_at, Date) <= filters.date_to)

        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_outward_summary(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """Fetch generic dispatch orders and posted Rings outward documents."""
        from app.models.logistics import DispatchOrder, DispatchOrderLine
        from app.models.customer import Customer
        from app.models.rings import RingsDocument, RingsDocumentLine

        generic_stmt = (
            select(
                DispatchOrder.dispatch_number,
                DispatchOrder.dispatch_date,
                Customer.name.label("customer_name"),
                Vendor.name.label("vendor_name"),
                Product.sku.label("product_code"),
                Product.name.label("product_name"),
                UOM.code.label("uom_code"),
                DispatchOrderLine.dispatched_qty,
                DispatchOrder.status,
                DispatchOrder.transporter_name,
                DispatchOrder.vehicle_number,
                DispatchOrder.driver_name,
                DispatchOrder.driver_phone,
                DispatchOrder.lr_number,
                DispatchOrder.eway_bill_number,
                func.cast(None, String).label("sln_challan_number"),
                func.cast(None, String).label("supplier_invoice_number"),
                func.cast(None, String).label("po_number"),
                func.cast(None, Numeric).label("rate"),
                func.cast(None, Date).label("challan_date"),
                func.nullif(Product.net_weight, 0).label("ring_weight"),
                func.cast(None, String).label("supplier_challan_number"),
                func.cast(None, Date).label("supplier_challan_date"),
            )
            .join(DispatchOrderLine, DispatchOrder.id == DispatchOrderLine.dispatch_order_id)
            .join(Product, DispatchOrderLine.product_id == Product.id)
            .join(UOM, DispatchOrderLine.uom_id == UOM.id)
            .outerjoin(Customer, DispatchOrder.customer_id == Customer.id)
            .outerjoin(Vendor, DispatchOrder.vendor_id == Vendor.id)
            
        )

        if company_id:
            generic_stmt = generic_stmt.where(DispatchOrder.company_id == company_id)
        if filters.vendor_id:
            generic_stmt = generic_stmt.where(DispatchOrder.vendor_id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            generic_stmt = generic_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "customer_name", None):
            generic_stmt = generic_stmt.where(Customer.name.ilike(f"%{filters.customer_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            generic_stmt = generic_stmt.where(
                or_(
                    DispatchOrder.dispatch_number.ilike(search_pat),
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                    Customer.name.ilike(search_pat),
                    Vendor.name.ilike(search_pat),
                    DispatchOrder.vehicle_number.ilike(search_pat),
                )
            )
        if filters.product_id:
            generic_stmt = generic_stmt.where(DispatchOrderLine.product_id == filters.product_id)
        if filters.date_from:
            generic_stmt = generic_stmt.where(DispatchOrder.dispatch_date >= filters.date_from)
        if filters.date_to:
            generic_stmt = generic_stmt.where(DispatchOrder.dispatch_date <= filters.date_to)

        rings_stmt = (
            select(
                RingsDocument.document_number.label("dispatch_number"),
                func.coalesce(RingsDocument.sln_challan_date, RingsDocument.created_at.cast(Date)).label("dispatch_date"),
                Customer.name.label("customer_name"), Vendor.name.label("vendor_name"),
                Product.sku.label("product_code"), Product.name.label("product_name"),
                UOM.code.label("uom_code"), RingsDocumentLine.quantity.label("dispatched_qty"),
                RingsDocument.status, RingsDocument.transporter_name, RingsDocument.vehicle_number,
                func.cast(None, String).label("driver_name"), func.cast(None, String).label("driver_phone"),
                RingsDocument.lr_number, RingsDocument.eway_bill_number, RingsDocument.sln_challan_number,
                RingsDocument.supplier_customer_invoice_number.label("supplier_invoice_number"),
                RingsDocument.po_number, RingsDocumentLine.unit_rate.label("rate"),
                RingsDocument.sln_challan_date.label("challan_date"),
                func.coalesce(
                    func.nullif(RingsDocumentLine.per_ring_weight, 0),
                    func.nullif(Product.net_weight, 0),
                ).label("ring_weight"),
                func.coalesce(
                    func.nullif(func.trim(RingsDocumentLine.source_document_number), ""),
                    func.nullif(func.trim(RingsDocument.supplier_document_number), ""),
                ).label("supplier_challan_number"),
                func.coalesce(
                    RingsDocumentLine.source_document_date,
                    RingsDocument.supplier_document_date,
                ).label("supplier_challan_date"),
            )
            .join(RingsDocumentLine, RingsDocument.id == RingsDocumentLine.document_id)
            .join(Product, RingsDocumentLine.product_id == Product.id)
            .join(UOM, RingsDocumentLine.uom_id == UOM.id)
            .outerjoin(Customer, RingsDocument.customer_id == Customer.id)
            .outerjoin(Vendor, RingsDocument.vendor_id == Vendor.id)
            .where(and_(RingsDocument.document_type == "OUTWARD", RingsDocument.status == "POSTED"))
        )
        if company_id:
            rings_stmt = rings_stmt.where(RingsDocument.company_id == company_id)
        if filters.vendor_id:
            rings_stmt = rings_stmt.where(RingsDocument.vendor_id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            rings_stmt = rings_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "customer_name", None):
            rings_stmt = rings_stmt.where(Customer.name.ilike(f"%{filters.customer_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            rings_stmt = rings_stmt.where(or_(RingsDocument.document_number.ilike(search_pat),
                RingsDocument.sln_challan_number.ilike(search_pat), Product.sku.ilike(search_pat),
                Product.name.ilike(search_pat), Customer.name.ilike(search_pat), Vendor.name.ilike(search_pat),
                RingsDocument.vehicle_number.ilike(search_pat)))
        if filters.product_id:
            rings_stmt = rings_stmt.where(RingsDocumentLine.product_id == filters.product_id)
        rings_date = func.coalesce(RingsDocument.sln_challan_date, RingsDocument.created_at.cast(Date))
        if filters.date_from:
            rings_stmt = rings_stmt.where(rings_date >= filters.date_from)
        if filters.date_to:
            rings_stmt = rings_stmt.where(rings_date <= filters.date_to)

        combined = generic_stmt.union_all(rings_stmt).subquery()
        stmt = select(combined).order_by(desc(combined.c.dispatch_date), combined.c.dispatch_number)
        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_outward_summary(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter
    ) -> int:
        from app.models.logistics import DispatchOrder, DispatchOrderLine
        from app.models.customer import Customer
        from app.models.rings import RingsDocument, RingsDocumentLine
        stmt = (
            select(func.count())
            .select_from(DispatchOrder)
            .join(DispatchOrderLine, DispatchOrder.id == DispatchOrderLine.dispatch_order_id)
            .join(Product, DispatchOrderLine.product_id == Product.id)
            .outerjoin(Customer, DispatchOrder.customer_id == Customer.id)
            .outerjoin(Vendor, DispatchOrder.vendor_id == Vendor.id)
            
        )

        if company_id:
            stmt = stmt.where(DispatchOrder.company_id == company_id)
        if company_id:
            stmt = stmt.where(DispatchOrder.company_id == company_id)
        if filters.vendor_id:
            stmt = stmt.where(DispatchOrder.vendor_id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            stmt = stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "customer_name", None):
            stmt = stmt.where(Customer.name.ilike(f"%{filters.customer_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            stmt = stmt.where(
                or_(
                    DispatchOrder.dispatch_number.ilike(search_pat),
                    Product.sku.ilike(search_pat),
                    Product.name.ilike(search_pat),
                    Customer.name.ilike(search_pat),
                    Vendor.name.ilike(search_pat),
                    DispatchOrder.vehicle_number.ilike(search_pat),
                )
            )
        if filters.product_id:
            stmt = stmt.where(DispatchOrderLine.product_id == filters.product_id)
        if filters.date_from:
            stmt = stmt.where(DispatchOrder.dispatch_date >= filters.date_from)
        if filters.date_to:
            stmt = stmt.where(DispatchOrder.dispatch_date <= filters.date_to)
        result = await self.db.execute(stmt)
        total = result.scalar_one()

        rings_stmt = (
            select(func.count()).select_from(RingsDocument)
            .join(RingsDocumentLine, RingsDocument.id == RingsDocumentLine.document_id)
            .join(Product, RingsDocumentLine.product_id == Product.id)
            .outerjoin(Customer, RingsDocument.customer_id == Customer.id)
            .outerjoin(Vendor, RingsDocument.vendor_id == Vendor.id)
            .where(and_(RingsDocument.document_type == "OUTWARD", RingsDocument.status == "POSTED"))
        )
        if company_id:
            rings_stmt = rings_stmt.where(RingsDocument.company_id == company_id)
        if filters.vendor_id:
            rings_stmt = rings_stmt.where(RingsDocument.vendor_id == filters.vendor_id)
        if getattr(filters, "vendor_name", None):
            rings_stmt = rings_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
        if getattr(filters, "customer_name", None):
            rings_stmt = rings_stmt.where(Customer.name.ilike(f"%{filters.customer_name}%"))
        if getattr(filters, "search", None):
            search_pat = f"%{filters.search}%"
            rings_stmt = rings_stmt.where(or_(RingsDocument.document_number.ilike(search_pat),
                RingsDocument.sln_challan_number.ilike(search_pat), Product.sku.ilike(search_pat),
                Product.name.ilike(search_pat), Customer.name.ilike(search_pat), Vendor.name.ilike(search_pat),
                RingsDocument.vehicle_number.ilike(search_pat)))
        if filters.product_id:
            rings_stmt = rings_stmt.where(RingsDocumentLine.product_id == filters.product_id)
        rings_date = func.coalesce(RingsDocument.sln_challan_date, RingsDocument.created_at.cast(Date))
        if filters.date_from:
            rings_stmt = rings_stmt.where(rings_date >= filters.date_from)
        if filters.date_to:
            rings_stmt = rings_stmt.where(rings_date <= filters.date_to)
        rings_result = await self.db.execute(rings_stmt)
        return total + rings_result.scalar_one()

    async def get_vendor_statement(
        self,
        company_id: uuid.UUID,
        filters: Any,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """
        Fetch Vendor Statement (Invoices and Payments combined).
        """
        from app.models.invoicing import Invoice, InvoicePayment
        from sqlalchemy import Numeric

        # Subquery for Invoices
        inv_stmt = select(
            Invoice.invoice_date.label("date"),
            Invoice.invoice_number.label("reference"),
            func.cast("Invoice", String).label("description"),
            func.cast(0, Numeric).label("debit"),
            Invoice.total_amount.label("credit")
        ).where(and_(
            Invoice.company_id == company_id,
            Invoice.vendor_id == filters.vendor_id
        ))

        # Subquery for Payments
        pay_stmt = select(
            InvoicePayment.payment_date.label("date"),
            InvoicePayment.payment_number.label("reference"),
            func.cast("Payment", String).label("description"),
            InvoicePayment.amount.label("debit"),
            func.cast(0, Numeric).label("credit")
        ).join(Invoice, InvoicePayment.invoice_id == Invoice.id).where(and_(
            InvoicePayment.company_id == company_id,
            Invoice.vendor_id == filters.vendor_id
        ))

        # Union all and sort
        stmt = inv_stmt.union_all(pay_stmt).order_by("date", "reference")

        if filters.date_from:
            # We need to wrap the union in a subquery to filter by date
            sub = stmt.subquery()
            stmt = select(sub).where(sub.c.date >= filters.date_from)
        if filters.date_to:
            sub = stmt.subquery()
            stmt = select(sub).where(sub.c.date <= filters.date_to)

        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_vendor_statement(
        self,
        company_id: uuid.UUID,
        filters: Any
    ) -> int:
        from app.models.invoicing import Invoice, InvoicePayment
        inv_stmt = select(func.count(Invoice.id)).where(and_(
            Invoice.company_id == company_id,
            Invoice.vendor_id == filters.vendor_id
        ))
        pay_stmt = select(func.count(InvoicePayment.id)).join(Invoice, InvoicePayment.invoice_id == Invoice.id).where(and_(
            InvoicePayment.company_id == company_id,
            Invoice.vendor_id == filters.vendor_id
        ))
        
        # This is a bit rough, but works for count
        res_inv = await self.db.execute(inv_stmt)
        res_pay = await self.db.execute(pay_stmt)
        return res_inv.scalar_one() + res_pay.scalar_one()


    async def get_vehicle_movement_report(
        self,
        company_id: uuid.UUID,
        filters: Any,
        skip: int = 0,
        limit: int = 100
    ) -> List[dict]:
        """Fetch Vehicle Movement Report from both outward dispatches and inward receipts."""
        from app.models.logistics import DispatchOrder, DispatchOrderLine
        from app.models.rings import RingsDocument, RingsDocumentLine
        from app.models.customer import Customer
        from app.models.vendor import Vendor
        from app.models.product import Product, UOM

        mov_type = getattr(filters, "movement_type", None)
        if mov_type:
            mov_type = mov_type.upper()

        queries = []

        # 1. OUTWARD Movements
        if mov_type != "INWARD":
            out_stmt = (
                select(
                    DispatchOrder.id.cast(String).label("id"),
                    DispatchOrder.vehicle_number,
                    func.coalesce(DispatchOrder.transporter_name, "Own Fleet").label("transporter_name"),
                    DispatchOrder.driver_name,
                    DispatchOrder.driver_phone,
                    func.cast("OUTWARD", String).label("movement_type"),
                    DispatchOrder.dispatch_number.label("reference_number"),
                    Customer.name.label("destination"),
                    Customer.name.label("party_name"),
                    Vendor.name.label("vendor_name"),
                    Customer.name.label("customer_name"),
                    Product.name.label("material_summary"),
                    DispatchOrderLine.dispatched_qty,
                    UOM.code.label("uom_code"),
                    DispatchOrder.dispatch_date.label("movement_date"),
                    DispatchOrder.status,
                    DispatchOrder.lr_number,
                    DispatchOrder.eway_bill_number,
                    func.cast(None, String).label("challan_number"),
                    func.cast(None, Numeric).label("basic_value"),
                    func.cast(None, Numeric).label("packing_weight"),
                )
                .join(DispatchOrderLine, DispatchOrder.id == DispatchOrderLine.dispatch_order_id)
                .join(Product, DispatchOrderLine.product_id == Product.id)
                .join(UOM, DispatchOrderLine.uom_id == UOM.id)
                .outerjoin(Customer, DispatchOrder.customer_id == Customer.id)
                .outerjoin(Vendor, DispatchOrder.vendor_id == Vendor.id)
                
            )
            if company_id:
                out_stmt = out_stmt.where(DispatchOrder.company_id == company_id)
            if filters.vehicle_number:
                out_stmt = out_stmt.where(DispatchOrder.vehicle_number.ilike(f"%{filters.vehicle_number}%"))
            if getattr(filters, "vendor_name", None):
                out_stmt = out_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
            if getattr(filters, "vendor_id", None):
                out_stmt = out_stmt.where(DispatchOrder.vendor_id == filters.vendor_id)
            if getattr(filters, "status", None):
                out_stmt = out_stmt.where(DispatchOrder.status == filters.status)
            if getattr(filters, "search", None):
                search_pat = f"%{filters.search}%"
                out_stmt = out_stmt.where(
                    or_(
                        DispatchOrder.vehicle_number.ilike(search_pat),
                        DispatchOrder.dispatch_number.ilike(search_pat),
                        DispatchOrder.driver_name.ilike(search_pat),
                        DispatchOrder.transporter_name.ilike(search_pat),
                        Customer.name.ilike(search_pat),
                        Vendor.name.ilike(search_pat),
                        Product.name.ilike(search_pat),
                    )
                )
            if filters.date_from:
                out_stmt = out_stmt.where(DispatchOrder.dispatch_date >= filters.date_from)
            if filters.date_to:
                out_stmt = out_stmt.where(DispatchOrder.dispatch_date <= filters.date_to)
            queries.append(out_stmt)

        # 2. INWARD Movements
        if mov_type != "OUTWARD":
            in_stmt = (
                select(
                    RingsDocument.id.cast(String).label("id"),
                    RingsDocument.vehicle_number,
                    func.coalesce(RingsDocument.transporter_name, "Carrier Transporter").label("transporter_name"),
                    func.cast("Carrier Driver", String).label("driver_name"),
                    func.cast("-", String).label("driver_phone"),
                    func.cast("INWARD", String).label("movement_type"),
                    RingsDocument.document_number.label("reference_number"),
                    func.cast("Central Godown", String).label("destination"),
                    Vendor.name.label("party_name"),
                    Vendor.name.label("vendor_name"),
                    func.cast(None, String).label("customer_name"),
                    Product.name.label("material_summary"),
                    RingsDocumentLine.quantity.label("dispatched_qty"),
                    UOM.code.label("uom_code"),
                    RingsDocument.received_date.label("movement_date"),
                    RingsDocument.status,
                    RingsDocument.lr_number,
                    RingsDocument.eway_bill_number,
                    func.coalesce(
                        func.nullif(RingsDocumentLine.source_document_number, ""),
                        RingsDocument.supplier_document_number,
                    ).label("challan_number"),
                    RingsDocumentLine.basic_value,
                    RingsDocumentLine.packing_weight,
                )
                .join(RingsDocumentLine, RingsDocument.id == RingsDocumentLine.document_id)
                .join(Product, RingsDocumentLine.product_id == Product.id)
                .join(UOM, RingsDocumentLine.uom_id == UOM.id)
                .outerjoin(Vendor, RingsDocument.vendor_id == Vendor.id)
                .where(and_(
                                        RingsDocument.document_type == "INWARD",
                    RingsDocument.vehicle_number.isnot(None)
                ))
            )
            if company_id:
                in_stmt = in_stmt.where(RingsDocument.company_id == company_id)
            if filters.vehicle_number:
                in_stmt = in_stmt.where(RingsDocument.vehicle_number.ilike(f"%{filters.vehicle_number}%"))
            if getattr(filters, "vendor_name", None):
                in_stmt = in_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
            if getattr(filters, "vendor_id", None):
                in_stmt = in_stmt.where(RingsDocument.vendor_id == filters.vendor_id)
            if getattr(filters, "status", None):
                in_stmt = in_stmt.where(RingsDocument.status == filters.status)
            if getattr(filters, "search", None):
                search_pat = f"%{filters.search}%"
                in_stmt = in_stmt.where(
                    or_(
                        RingsDocument.vehicle_number.ilike(search_pat),
                        RingsDocument.document_number.ilike(search_pat),
                        RingsDocument.transporter_name.ilike(search_pat),
                        Vendor.name.ilike(search_pat),
                        Product.name.ilike(search_pat),
                    )
                )
            if filters.date_from:
                in_stmt = in_stmt.where(RingsDocument.received_date >= filters.date_from)
            if filters.date_to:
                in_stmt = in_stmt.where(RingsDocument.received_date <= filters.date_to)
            queries.append(in_stmt)

        if not queries:
            return []

        if len(queries) == 1:
            stmt = queries[0].order_by(desc("movement_date"), "reference_number")
        else:
            combined = queries[0].union_all(queries[1])
            sub = combined.subquery()
            stmt = select(sub).order_by(desc(sub.c.movement_date), sub.c.reference_number)

        stmt = stmt.offset(skip).limit(limit)
        result = await self.db.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def count_vehicle_movement_report(
        self,
        company_id: uuid.UUID,
        filters: Any
    ) -> int:
        from app.models.logistics import DispatchOrder, DispatchOrderLine
        from app.models.rings import RingsDocument, RingsDocumentLine
        from app.models.vendor import Vendor

        mov_type = getattr(filters, "movement_type", None)
        if mov_type:
            mov_type = mov_type.upper()

        total = 0

        if mov_type != "INWARD":
            out_stmt = (
                select(func.count())
                .select_from(DispatchOrder)
                .join(DispatchOrderLine, DispatchOrder.id == DispatchOrderLine.dispatch_order_id)
                .outerjoin(Vendor, DispatchOrder.vendor_id == Vendor.id)
                
            )
            if company_id:
                out_stmt = out_stmt.where(DispatchOrder.company_id == company_id)
            if filters.vehicle_number:
                out_stmt = out_stmt.where(DispatchOrder.vehicle_number.ilike(f"%{filters.vehicle_number}%"))
            if getattr(filters, "vendor_name", None):
                out_stmt = out_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
            if getattr(filters, "vendor_id", None):
                out_stmt = out_stmt.where(DispatchOrder.vendor_id == filters.vendor_id)
            if getattr(filters, "status", None):
                out_stmt = out_stmt.where(DispatchOrder.status == filters.status)
            if getattr(filters, "search", None):
                search_pat = f"%{filters.search}%"
                out_stmt = out_stmt.where(
                    or_(
                        DispatchOrder.vehicle_number.ilike(search_pat),
                        DispatchOrder.dispatch_number.ilike(search_pat),
                        DispatchOrder.driver_name.ilike(search_pat),
                        DispatchOrder.transporter_name.ilike(search_pat),
                        Customer.name.ilike(search_pat),
                        Vendor.name.ilike(search_pat),
                        Product.name.ilike(search_pat),
                    )
                )
            if filters.date_from:
                out_stmt = out_stmt.where(DispatchOrder.dispatch_date >= filters.date_from)
            if filters.date_to:
                out_stmt = out_stmt.where(DispatchOrder.dispatch_date <= filters.date_to)
            res_out = await self.db.execute(out_stmt)
            total += res_out.scalar_one()

        if mov_type != "OUTWARD":
            in_stmt = (
                select(func.count())
                .select_from(RingsDocument)
                .join(RingsDocumentLine, RingsDocument.id == RingsDocumentLine.document_id)
                .outerjoin(Vendor, RingsDocument.vendor_id == Vendor.id)
                .where(and_(
                                        RingsDocument.document_type == "INWARD",
                    RingsDocument.vehicle_number.isnot(None)
                ))
            )
            if company_id:
                in_stmt = in_stmt.where(RingsDocument.company_id == company_id)
            if filters.vehicle_number:
                in_stmt = in_stmt.where(RingsDocument.vehicle_number.ilike(f"%{filters.vehicle_number}%"))
            if getattr(filters, "vendor_name", None):
                in_stmt = in_stmt.where(Vendor.name.ilike(f"%{filters.vendor_name}%"))
            if getattr(filters, "vendor_id", None):
                in_stmt = in_stmt.where(RingsDocument.vendor_id == filters.vendor_id)
            if getattr(filters, "status", None):
                in_stmt = in_stmt.where(RingsDocument.status == filters.status)
            if getattr(filters, "search", None):
                search_pat = f"%{filters.search}%"
                in_stmt = in_stmt.where(
                    or_(
                        RingsDocument.vehicle_number.ilike(search_pat),
                        RingsDocument.document_number.ilike(search_pat),
                        RingsDocument.transporter_name.ilike(search_pat),
                        Vendor.name.ilike(search_pat),
                        Product.name.ilike(search_pat),
                    )
                )
            if filters.date_from:
                in_stmt = in_stmt.where(RingsDocument.received_date >= filters.date_from)
            if filters.date_to:
                in_stmt = in_stmt.where(RingsDocument.received_date <= filters.date_to)
            res_in = await self.db.execute(in_stmt)
            total += res_in.scalar_one()

        return total
