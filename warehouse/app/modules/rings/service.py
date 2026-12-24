import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import get_audit_names, log_audit
from app.core.constants import (
    AuditAction,
    InvoiceWorkflow,
    RingsDocumentStatus,
    RingsDocumentType,
)
from app.core.exceptions import ConflictException, NotFoundException, ValidationException
from app.core.sequence import SequenceGenerator
from app.models.company import Company
from app.models.customer import Customer
from app.models.product import Product
from app.models.warehouse import Location, Warehouse
from app.models.rings import RingsDocument, RingsDocumentLine, RingsSupplierType
from app.models.vendor import Vendor
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.schemas import StockReceiptCreate, StockReceiptLineCreate
from app.modules.inventory.service import InventoryService
from app.modules.rings.calc import (
    basic_value,
    box_star_qty,
    received_quantity,
    ring_weight_total,
)
from app.modules.rings.repository import RingsRepository
from app.modules.rings.schemas import (
    RingsDayCloseRow,
    RingsDispatchRequest,
    RingsDocumentResponse,
    RingsInwardCreate,
    RingsLineCreate,
    RingsLineResponse,
    RingsPickCreate,
    RingsSalesRow,
    RingsStockRow,
    RingsSupplierTypeResponse,
)

JOB_WORK_WORKFLOWS = {InvoiceWorkflow.JOB_WORK.value}
DIRECT_WORKFLOWS = {InvoiceWorkflow.DIRECT_INVOICE.value}


def _line_packing_ratio(line: RingsDocumentLine) -> str | None:
    detail = (line.packing_detail or "").strip()
    if detail.endswith(")") and "(" in detail:
        inner = detail[detail.rfind("(") + 1 : -1].strip()
        if inner:
            return inner
    if detail and all(part.isdigit() for part in detail.replace("+", " ").split()):
        return detail
    product = line.product
    ratio = (product.packing_ratio or "").strip() if product else ""
    return ratio or None


def _serialize_supplier_type(row: RingsSupplierType) -> RingsSupplierTypeResponse:
    product = row.product
    return RingsSupplierTypeResponse(
        id=row.id,
        vendor_id=row.vendor_id,
        product_id=row.product_id,
        product_sku=product.sku if product else None,
        product_name=product.name if product else None,
        uom_id=product.uom_id if product else None,
        per_ring_weight=row.per_ring_weight if row.per_ring_weight is not None else (
            product.net_weight if product else None
        ),
        unit_rate=row.unit_rate,
        packing_ratio=product.packing_ratio if product else None,
    )


class RingsService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = RingsRepository(db)
        self.inv_repo = InventoryRepository(db)

    def _serialize(
        self,
        doc: RingsDocument,
        created_by: str | None = None,
        updated_by: str | None = None,
    ) -> RingsDocumentResponse:
        lines = [
            RingsLineResponse(
                id=line.id,
                vendor_id=line.vendor_id or doc.vendor_id,
                vendor_name=(line.vendor.name if line.vendor else None) or (doc.vendor.name if doc.vendor else None),
                product_id=line.product_id,
                product_sku=line.product.sku if line.product else None,
                product_name=line.product.name if line.product else None,
                uom_id=line.uom_id,
                uom_code=line.uom.code if line.uom else None,
                heat_number=line.heat_number,
                pallet_count=line.pallet_count,
                qty_per_pallet=line.qty_per_pallet,
                box_count=line.box_count,
                qty_per_box=line.qty_per_box,
                quantity=line.quantity,
                short_quantity=line.short_quantity,
                unit_rate=line.unit_rate,
                basic_value=line.basic_value,
                per_ring_weight=line.per_ring_weight,
                packing_detail=line.packing_detail,
                packing_ratio=_line_packing_ratio(line),
                part_number=line.part_number or (line.product.part_number if line.product else None),
                supplier_tax_invoice_number=line.supplier_tax_invoice_number,
                remarks=line.remarks,
                hsn_code=line.product.hsn_code if line.product else None,
                gst_percent=Decimal("0"),
                source_document_number=line.source_document_number,
                source_document_date=line.source_document_date,
                reference_number=line.reference_number,
                reference_date=line.reference_date,
                lr_number=line.lr_number,
                lr_date=line.lr_date,
                vehicle_number=line.vehicle_number,
                transporter_name=line.transporter_name,
                received_date=line.received_date,
                packing_weight=line.packing_weight or Decimal("0"),
            )
            for line in (doc.lines or [])
        ]
        return RingsDocumentResponse(
            id=doc.id,
            company_id=doc.company_id,
            warehouse_id=doc.warehouse_id,
            warehouse_name=doc.warehouse.name if doc.warehouse else None,
            vendor_id=doc.vendor_id,
            vendor_name=doc.vendor.name if doc.vendor else None,
            customer_id=doc.customer_id,
            customer_name=doc.customer.name if doc.customer else None,
            parent_document_id=doc.parent_document_id,
            stock_transaction_id=doc.stock_transaction_id,
            document_number=doc.document_number,
            document_type=doc.document_type,
            workflow=doc.workflow,
            status=doc.status,
            supplier_document_number=doc.supplier_document_number,
            supplier_document_date=doc.supplier_document_date,
            reference_date=doc.reference_date,
            received_date=doc.received_date,
            lr_number=doc.lr_number,
            lr_date=doc.lr_date,
            transporter_name=doc.transporter_name,
            vehicle_number=doc.vehicle_number,
            eway_bill_number=doc.eway_bill_number,
            po_number=doc.po_number,
            po_date=doc.po_date,
            packing_weight=doc.packing_weight,
            gross_weight=doc.gross_weight,
            sln_challan_number=doc.sln_challan_number,
            sln_challan_date=doc.sln_challan_date,
            supplier_customer_invoice_number=doc.supplier_customer_invoice_number,
            supplier_tax_invoice_number=doc.supplier_tax_invoice_number,
            supplier_customer_invoice_date=doc.supplier_customer_invoice_date,
            supplier_invoice_value=doc.supplier_invoice_value,
            generates_sln_tax_invoice=False,
            remarks=doc.remarks,
            lines=lines,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
            created_by_id=doc.created_by_id,
            updated_by_id=doc.updated_by_id,
            created_by=created_by,
            updated_by=updated_by,
        )

    async def list_supplier_types(
        self, company_id: uuid.UUID, vendor_id: uuid.UUID
    ) -> list[RingsSupplierTypeResponse]:
        stmt = (
            select(RingsSupplierType)
            .where(
                RingsSupplierType.company_id == company_id,
                RingsSupplierType.vendor_id == vendor_id,
                RingsSupplierType.is_active.is_(True),
            )
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        rows = sorted(rows, key=lambda row: (row.product.sku.lower() if row.product and row.product.sku else ""))
        return [_serialize_supplier_type(row) for row in rows]

    async def _get_vendor(self, vendor_id: uuid.UUID, company_id: uuid.UUID) -> Vendor:
        stmt = select(Vendor).where(Vendor.id == vendor_id, Vendor.company_id == company_id)
        vendor = (await self.db.execute(stmt)).scalar_one_or_none()
        if not vendor:
            raise NotFoundException("Supplier not found")
        return vendor

    def _resolve_workflow(self, vendor: Vendor, requested: str | None) -> str:
        master = (vendor.invoice_workflow or InvoiceWorkflow.STANDARD.value).upper()
        requested_clean = (requested or "").strip().upper() or None
        if master == InvoiceWorkflow.BOTH.value:
            if requested_clean not in (
                InvoiceWorkflow.JOB_WORK.value,
                InvoiceWorkflow.DIRECT_INVOICE.value,
            ):
                raise ValidationException(
                    "Select Job Work or Direct Invoice for this supplier",
                    details={"error_code": "WORKFLOW_REQUIRED"},
                )
            return requested_clean
        if master in (InvoiceWorkflow.JOB_WORK.value, InvoiceWorkflow.DIRECT_INVOICE.value):
            if requested_clean and requested_clean != master:
                raise ValidationException(
                    f"Supplier is configured for {master.replace('_', ' ').title()} only",
                    details={"error_code": "WORKFLOW_MISMATCH"},
                )
            return master
        if requested_clean in (
            InvoiceWorkflow.JOB_WORK.value,
            InvoiceWorkflow.DIRECT_INVOICE.value,
        ):
            return requested_clean
        raise ValidationException(
            "Set the supplier invoice workflow to Job Work or Direct Invoice first",
            details={"error_code": "WORKFLOW_NOT_CONFIGURED"},
        )

    async def _default_location(self, warehouse_id: uuid.UUID, company_id: uuid.UUID):
        loc_stmt = (
            select(Location)
            .where(Location.warehouse_id == warehouse_id, Location.company_id == company_id)
            .limit(1)
        )
        loc = (await self.db.execute(loc_stmt)).scalar_one_or_none()
        if not loc:
            raise ValidationException("No storage location found in this warehouse")
        return loc

    async def _build_lines(
        self,
        lines_in: list[RingsLineCreate],
        company_id: uuid.UUID,
        location_id: uuid.UUID,
        vendor: Vendor | None = None,
    ) -> tuple[list[RingsDocumentLine], Decimal]:
        built: list[RingsDocumentLine] = []
        ring_mass = Decimal("0")
        for item in lines_in:
            product = (
                await self.db.execute(
                    select(Product).where(Product.id == item.product_id, Product.company_id == company_id)
                )
            ).scalar_one_or_none()
            if not product:
                raise NotFoundException(f"Product {item.product_id} not found")
            uom_id = item.uom_id or product.uom_id
            qty = item.quantity or received_quantity(
                item.pallet_count, item.qty_per_pallet, item.box_count, item.qty_per_box
            )
            if qty <= 0:
                raise ValidationException("Line quantity must be greater than zero")

            line_vendor_id = getattr(item, "vendor_id", None) or (vendor.id if vendor else None)
            p_count = int(item.pallet_count or 0)
            p_qty = Decimal(str(item.qty_per_pallet or 0))
            b_count = int(item.box_count or 0)
            b_qty = Decimal(str(item.qty_per_box or 0))

            ring_wt = item.per_ring_weight if item.per_ring_weight is not None else (product.net_weight or Decimal("0"))
            line = RingsDocumentLine(
                product_id=product.id,
                uom_id=uom_id,
                location_id=location_id,
                vendor_id=line_vendor_id,
                heat_number=(item.heat_number or "").strip(),
                pallet_count=p_count,
                qty_per_pallet=p_qty,
                box_count=b_count,
                qty_per_box=b_qty,
                quantity=qty,
                short_quantity=item.short_quantity,
                unit_rate=item.unit_rate,
                basic_value=basic_value(qty, item.unit_rate),
                per_ring_weight=ring_wt,
                packing_detail=item.packing_detail,
                part_number=(item.part_number.strip() if item.part_number else None),
                supplier_tax_invoice_number=(
                    item.supplier_tax_invoice_number.strip()
                    if getattr(item, "supplier_tax_invoice_number", None)
                    else None
                ),
                remarks=(item.remarks.strip() if item.remarks else None),
                source_document_number=(
                    item.source_document_number.strip() if item.source_document_number else None
                ),
                source_document_date=item.source_document_date,
                reference_number=(
                    item.reference_number.strip() if item.reference_number else None
                ),
                reference_date=item.reference_date,
                lr_number=item.lr_number.strip() if item.lr_number else None,
                lr_date=item.lr_date,
                vehicle_number=(
                    item.vehicle_number.strip().replace(" ", "")
                    if item.vehicle_number
                    else None
                ),
                transporter_name=(item.transporter_name.strip() if item.transporter_name else None),
                received_date=item.received_date,
                packing_weight=item.packing_weight or Decimal("0"),
            )
            built.append(line)
            ring_mass += ring_weight_total(qty, ring_wt)
        return built, ring_mass

    async def _reserve_pick_lines(
        self,
        lines: list[RingsDocumentLine],
        *,
        company_id: uuid.UUID,
        warehouse_id: uuid.UUID,
        vendor: Vendor | None,
        exclude_pick_id: uuid.UUID | None = None,
    ) -> None:
        requested: dict[tuple, Decimal] = {}
        for line in lines:
            line_vendor = line.vendor_id or (vendor.id if vendor else None)
            if not line_vendor:
                raise ValidationException(f"Supplier is required for heat {line.heat_number}")
            key = (line_vendor, line.product_id, line.heat_number)
            requested[key] = requested.get(key, Decimal("0")) + line.quantity

        reserved = await self.repo.draft_pick_qty_by_heat(
            company_id, exclude_pick_id=exclude_pick_id
        )
        for line in lines:
            line_vendor = line.vendor_id or (vendor.id if vendor else None)
            quant = await self.repo.find_heat_quant(
                company_id=company_id,
                warehouse_id=warehouse_id,
                vendor_id=line_vendor,
                product_id=line.product_id,
                heat_number=line.heat_number,
            )
            held = reserved.get((line_vendor, line.product_id, line.heat_number.strip()), Decimal("0"))
            on_hand = quant.quantity_available if quant else Decimal("0")
            available = on_hand - held
            need = requested[(line_vendor, line.product_id, line.heat_number)]
            if available < need:
                raise ConflictException(
                    f"Insufficient stock for heat {line.heat_number}. "
                    f"Requested {need}, available {available}",
                    error_code="INSUFFICIENT_STOCK",
                )
            if quant:
                line.location_id = quant.location_id

        requested_challans: dict[tuple, Decimal] = {}
        for line in lines:
            if line.source_document_number:
                key = (
                    line.vendor_id or (vendor.id if vendor else None), line.product_id,
                    line.heat_number.strip(), line.source_document_number.strip(),
                )
                requested_challans[key] = requested_challans.get(key, Decimal("0")) + line.quantity
        if requested_challans:
            lots = await self.list_picking_stock(company_id, warehouse_id, exclude_pick_id=exclude_pick_id)
            available_challans = {
                (lot.vendor_id, lot.product_id, lot.heat_number, lot.dc_number): lot.quantity_available
                for lot in lots
            }
            for key, quantity in requested_challans.items():
                available = available_challans.get(key, Decimal("0"))
                if quantity > available:
                    raise ConflictException(
                        f"Challan {key[-1]} has {available} available for heat {key[-2]}. Requested {quantity}.",
                        error_code="INSUFFICIENT_CHALLAN_STOCK",
                    )

    async def create_inward(
        self, payload: RingsInwardCreate, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> RingsDocumentResponse:
        wh = (
            await self.db.execute(
                select(Warehouse).where(
                    Warehouse.id == payload.warehouse_id, Warehouse.company_id == company_id
                )
            )
        ).scalar_one_or_none()
        if not wh:
            raise NotFoundException("Warehouse not found")
        vendor = await self._get_vendor(payload.vendor_id, company_id)
        workflow = self._resolve_workflow(vendor, payload.workflow)

        if payload.customer_id:
            cust = (
                await self.db.execute(
                    select(Customer).where(
                        Customer.id == payload.customer_id, Customer.company_id == company_id
                    )
                )
            ).scalar_one_or_none()
            if not cust:
                raise NotFoundException("Customer not found")

        duplicate = await self.repo.find_duplicate_inward(
            company_id, vendor.id, workflow, payload.supplier_document_number
        )
        if duplicate:
            raise ConflictException(
                f"Inward already exists for document {payload.supplier_document_number}",
                error_code="DUPLICATE_INWARD",
            )

        if workflow == InvoiceWorkflow.JOB_WORK.value:
            payload.supplier_customer_invoice_number = None
            payload.supplier_invoice_value = None

        location = await self._default_location(payload.warehouse_id, company_id)
        lines, ring_mass = await self._build_lines(payload.lines, company_id, location.id, vendor=vendor)
        packing = payload.packing_weight or Decimal("0")
        g_weight = (ring_mass + packing).quantize(Decimal("0.001"))

        doc_no = await SequenceGenerator.get_next_number(
            self.db, document_type="RIN", company_id=company_id
        )
        doc = RingsDocument(
            company_id=company_id,
            warehouse_id=payload.warehouse_id,
            vendor_id=vendor.id,
            customer_id=payload.customer_id,
            document_number=doc_no,
            document_type=RingsDocumentType.INWARD.value,
            workflow=workflow,
            status=RingsDocumentStatus.POSTED.value,
            supplier_document_number=payload.supplier_document_number.strip(),
            supplier_document_date=payload.supplier_document_date,
            reference_date=payload.reference_date,
            received_date=payload.received_date or payload.supplier_document_date or date.today(),
            lr_number=payload.lr_number,
            lr_date=payload.lr_date,
            transporter_name=payload.transporter_name,
            vehicle_number=payload.vehicle_number,
            po_number=payload.po_number,
            po_date=payload.po_date,
            packing_weight=packing,
            gross_weight=g_weight,
            supplier_customer_invoice_number=payload.supplier_customer_invoice_number,
            supplier_customer_invoice_date=payload.supplier_customer_invoice_date,
            supplier_invoice_value=payload.supplier_invoice_value,
            remarks=payload.remarks,
            created_by_id=user_id,
        )
        doc.lines = lines
        self.db.add(doc)
        await self.db.flush()

        receipt_lines = []
        for line in lines:
            heat = (line.heat_number or "").strip()
            batch = heat or f"OPEN-{doc_no.replace('/', '-')}-{str(line.id)[:8]}"
            receipt_lines.append(
                StockReceiptLineCreate(
                    product_id=line.product_id,
                    uom_id=line.uom_id,
                    destination_location_id=location.id,
                    quantity=line.quantity,
                    vendor_id=vendor.id,
                    batch_number=batch,
                    unit_cost=line.unit_rate,
                    remarks=f"Rings inward {doc_no} heat {batch}",
                )
            )
        ref_type = (
            "SUPPLIER_CHALLAN"
            if workflow == InvoiceWorkflow.JOB_WORK.value
            else "SUPPLIER_INVOICE"
        )
        inv_service = InventoryService(self.db)
        trx = await inv_service.process_receipt(
            StockReceiptCreate(
                warehouse_id=payload.warehouse_id,
                partner_vendor_id=vendor.id,
                reference_document_type=ref_type,
                reference_document_number=payload.supplier_document_number.strip(),
                remarks=f"Rings {workflow} inward {doc_no}",
                lines=receipt_lines,
            ),
            company_id,
            user_id,
        )
        doc.stock_transaction_id = trx.id
        await self.db.flush()

        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.CREATE.value,
            module="rings",
            entity_name="RingsDocument",
            entity_id=str(doc.id),
            new_values={"document_number": doc_no, "workflow": workflow},
        )
        await self.db.commit()
        saved = await self.repo.get_by_id(doc.id, company_id)
        return self._serialize(saved)

    async def _ensure_unique_supplier_tax_invoice(
        self,
        company_id: uuid.UUID,
        invoice_number: str | None,
        exclude_challan_id: uuid.UUID | None = None,
    ) -> str | None:
        cleaned = (invoice_number or "").strip() or None
        if not cleaned:
            return None
        from app.models.sales_tax_tracking import SalesTaxInvoiceTracking

        stmt = select(SalesTaxInvoiceTracking.id).where(
            SalesTaxInvoiceTracking.company_id == company_id,
            SalesTaxInvoiceTracking.is_active.is_(True),
            func.lower(SalesTaxInvoiceTracking.invoice_number) == cleaned.lower(),
        )
        if exclude_challan_id is not None:
            stmt = stmt.where(SalesTaxInvoiceTracking.delivery_challan_id != exclude_challan_id)
        if await self.db.scalar(stmt):
            raise ConflictException("Supplier tax invoice number already exists")
        return cleaned

    async def _resolve_pick_supplier_tax_invoice(
        self,
        company_id: uuid.UUID,
        header_invoice: str | None,
        lines: list[RingsDocumentLine],
        exclude_challan_id: uuid.UUID | None = None,
    ) -> str | None:
        header_clean = await self._ensure_unique_supplier_tax_invoice(
            company_id, header_invoice, exclude_challan_id=exclude_challan_id
        )
        distinct_line_invoices: list[str] = []
        for line in lines:
            cleaned_line = await self._ensure_unique_supplier_tax_invoice(
                company_id,
                line.supplier_tax_invoice_number,
                exclude_challan_id=exclude_challan_id,
            )
            line.supplier_tax_invoice_number = cleaned_line
            if cleaned_line and cleaned_line not in distinct_line_invoices:
                distinct_line_invoices.append(cleaned_line)
        if header_clean:
            return header_clean
        if not distinct_line_invoices:
            return None
        return ", ".join(distinct_line_invoices)[:100]

    async def create_pick(
        self, payload: RingsPickCreate, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> RingsDocumentResponse:
        first_line_vendor = payload.lines[0].vendor_id if payload.lines else None
        primary_vendor_id = payload.vendor_id or first_line_vendor
        vendor = await self._get_vendor(primary_vendor_id, company_id) if primary_vendor_id else None
        
        workflow = payload.workflow
        if not workflow:
            if vendor:
                workflow = self._resolve_workflow(vendor, payload.workflow)
            else:
                workflow = InvoiceWorkflow.JOB_WORK.value

        location = await self._default_location(payload.warehouse_id, company_id)
        lines, ring_mass = await self._build_lines(payload.lines, company_id, location.id, vendor=vendor)
        packing = payload.packing_weight or sum((line.packing_weight or Decimal("0") for line in lines), Decimal("0"))

        await self._reserve_pick_lines(
            lines,
            company_id=company_id,
            warehouse_id=payload.warehouse_id,
            vendor=vendor,
        )

        first = lines[0]
        invoice_no = (
            (payload.supplier_document_number or first.source_document_number or first.heat_number or "")
            .strip()
        )
        doc_no = await SequenceGenerator.get_next_number(
            self.db, document_type="RPK", company_id=company_id
        )
        tax_invoice_no = await self._resolve_pick_supplier_tax_invoice(
            company_id, payload.supplier_tax_invoice_number, lines
        )
        doc = RingsDocument(
            company_id=company_id,
            warehouse_id=payload.warehouse_id,
            vendor_id=primary_vendor_id,
            customer_id=payload.customer_id,
            parent_document_id=payload.parent_document_id,
            document_number=doc_no,
            document_type=RingsDocumentType.PICK.value,
            supplier_tax_invoice_number=tax_invoice_no,
            workflow=workflow,
            status=RingsDocumentStatus.DRAFT.value,
            supplier_document_number=invoice_no,
            supplier_document_date=payload.supplier_document_date or first.source_document_date,
            received_date=payload.received_date or first.received_date,
            transporter_name=payload.transporter_name or first.transporter_name,
            vehicle_number=payload.vehicle_number,
            po_number=payload.po_number,
            packing_weight=packing,
            gross_weight=(ring_mass + packing).quantize(Decimal("0.001")),
            remarks=payload.remarks,
            created_by_id=user_id,
        )
        doc.lines = lines
        self.db.add(doc)
        await self.db.flush()
        await self.db.commit()
        saved = await self.repo.get_by_id(doc.id, company_id)
        return self._serialize(saved)

    async def update_inward(
        self,
        inward_id: uuid.UUID,
        payload: RingsInwardCreate,
        company_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> RingsDocumentResponse:
        inward = await self.repo.get_by_id(inward_id, company_id)
        if not inward or inward.document_type != RingsDocumentType.INWARD.value:
            raise NotFoundException("Rings inward not found")
        if inward.status == RingsDocumentStatus.CANCELLED.value:
            raise ConflictException("Deleted inward transactions cannot be edited")

        warehouse = (
            await self.db.execute(
                select(Warehouse).where(
                    Warehouse.id == payload.warehouse_id,
                    Warehouse.company_id == company_id,
                )
            )
        ).scalar_one_or_none()
        if not warehouse:
            raise NotFoundException("Warehouse not found")
        vendor = await self._get_vendor(payload.vendor_id, company_id)
        workflow = self._resolve_workflow(vendor, payload.workflow)
        duplicate = await self.repo.find_duplicate_inward(
            company_id, vendor.id, workflow, payload.supplier_document_number
        )
        if duplicate and duplicate.id != inward.id:
            raise ConflictException(
                f"Inward already exists for document {payload.supplier_document_number}",
                error_code="DUPLICATE_INWARD",
            )

        await self._reverse_inward_stock(inward, company_id, user_id, "edit")
        location = await self._default_location(payload.warehouse_id, company_id)
        lines, ring_mass = await self._build_lines(
            payload.lines, company_id, location.id, vendor=vendor
        )
        packing = payload.packing_weight or Decimal("0")

        inward.warehouse_id = payload.warehouse_id
        inward.vendor_id = vendor.id
        inward.customer_id = payload.customer_id
        inward.workflow = workflow
        inward.status = RingsDocumentStatus.POSTED.value
        inward.supplier_document_number = payload.supplier_document_number.strip()
        inward.supplier_document_date = payload.supplier_document_date
        inward.reference_date = payload.reference_date
        inward.received_date = (
            payload.received_date or payload.supplier_document_date or date.today()
        )
        inward.lr_number = payload.lr_number
        inward.lr_date = payload.lr_date
        inward.transporter_name = payload.transporter_name
        inward.vehicle_number = payload.vehicle_number
        inward.po_number = payload.po_number
        inward.po_date = payload.po_date
        inward.packing_weight = packing
        inward.gross_weight = (ring_mass + packing).quantize(Decimal("0.001"))
        inward.supplier_customer_invoice_number = payload.supplier_customer_invoice_number
        inward.supplier_customer_invoice_date = payload.supplier_customer_invoice_date
        inward.supplier_invoice_value = payload.supplier_invoice_value
        inward.remarks = payload.remarks
        inward.updated_by_id = user_id
        inward.lines.clear()
        inward.lines = lines
        await self.db.flush()

        receipt_lines = []
        for line in lines:
            heat = (line.heat_number or "").strip()
            batch = heat or f"OPEN-{inward.document_number.replace('/', '-')}-{str(line.id)[:8]}"
            receipt_lines.append(
                StockReceiptLineCreate(
                    product_id=line.product_id,
                    uom_id=line.uom_id,
                    destination_location_id=location.id,
                    quantity=line.quantity,
                    vendor_id=vendor.id,
                    batch_number=batch,
                    unit_cost=line.unit_rate,
                    remarks=f"Rings inward {inward.document_number} heat {batch} (edit)",
                )
            )
        ref_type = (
            "SUPPLIER_CHALLAN"
            if workflow == InvoiceWorkflow.JOB_WORK.value
            else "SUPPLIER_INVOICE"
        )
        transaction = await InventoryService(self.db).process_receipt(
            StockReceiptCreate(
                warehouse_id=payload.warehouse_id,
                partner_vendor_id=vendor.id,
                reference_document_type=ref_type,
                reference_document_number=payload.supplier_document_number.strip(),
                remarks=f"Rings {workflow} inward {inward.document_number} (edit)",
                lines=receipt_lines,
            ),
            company_id,
            user_id,
        )
        inward.stock_transaction_id = transaction.id
        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.UPDATE.value,
            module="rings",
            entity_name="RingsDocument",
            entity_id=str(inward.id),
            new_values={
                "document_number": inward.document_number,
                "supplier_document_number": inward.supplier_document_number,
            },
        )
        await self.db.commit()
        saved = await self.repo.get_by_id(inward.id, company_id)
        return self._serialize(saved)

    async def delete_inward(
        self, inward_id: uuid.UUID, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        inward = await self.repo.get_by_id(inward_id, company_id)
        if not inward or inward.document_type != RingsDocumentType.INWARD.value:
            raise NotFoundException("Rings inward not found")
        document_number = inward.document_number
        if inward.status == RingsDocumentStatus.POSTED.value:
            await self._reverse_inward_stock(inward, company_id, user_id, "delete")
        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.DELETE.value,
            module="rings",
            entity_name="RingsDocument",
            entity_id=str(inward.id),
            new_values={
                "document_number": document_number,
                "status": "DELETED",
            },
        )
        # This endpoint is an explicit hard delete.  Stock is reversed above for
        # posted documents; lines are removed by the document relationship's
        # delete-orphan cascade.  Superseded stock journals remain as audit data
        # but operational stock/ledger/report queries exclude them.
        await self.db.delete(inward)
        await self.db.commit()

    async def _reverse_inward_stock(
        self,
        inward: RingsDocument,
        company_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str,
    ) -> None:
        from app.core.constants import MoveState, TransactionStatus, TransactionType
        from app.models.inventory import StockMove, StockTransaction

        location = await self._default_location(inward.warehouse_id, company_id)
        receipt_moves = []
        if inward.stock_transaction_id:
            receipt_moves = list(
                (
                    await self.db.execute(
                        select(StockMove).where(
                            StockMove.transaction_id == inward.stock_transaction_id
                        )
                    )
                )
                .scalars()
                .all()
            )
        used_move_ids = set()
        adjustments = []
        for line in inward.lines:
            vendor_id = line.vendor_id or inward.vendor_id
            batch = (line.heat_number or "").strip()
            original_move = next(
                (
                    move
                    for move in receipt_moves
                    if move.id not in used_move_ids
                    and move.product_id == line.product_id
                    and move.vendor_id == vendor_id
                ),
                None,
            )
            if original_move:
                used_move_ids.add(original_move.id)
                batch = original_move.batch_number or batch
            quant = await self.repo.find_heat_quant(
                company_id=company_id,
                warehouse_id=inward.warehouse_id,
                vendor_id=vendor_id,
                product_id=line.product_id,
                heat_number=batch,
                for_update=True,
            )
            if not quant and original_move:
                quant = await self.inv_repo.get_quant(
                    company_id=company_id,
                    warehouse_id=inward.warehouse_id,
                    location_id=original_move.destination_location_id,
                    product_id=line.product_id,
                    vendor_id=vendor_id,
                    batch_number=batch,
                    for_update=True,
                )
            if not quant or quant.quantity_available < line.quantity:
                available = quant.quantity_available if quant else Decimal("0")
                raise ConflictException(
                    f"Cannot {reason} inward {inward.document_number}: heat {batch or '-'} "
                    f"has only {available} available; {line.quantity} must be reversed. "
                    "Cancel dependent picks/dispatches first.",
                    error_code="INWARD_STOCK_ALREADY_USED",
                )
            adjustments.append((line, quant, vendor_id, batch))

        trx_number = await SequenceGenerator.get_next_number(
            self.db, document_type="RAD", company_id=company_id
        )
        transaction = StockTransaction(
            company_id=company_id,
            warehouse_id=inward.warehouse_id,
            transaction_number=trx_number,
            transaction_type=TransactionType.ADJUSTMENT.value,
            status=TransactionStatus.COMPLETED.value,
            reference_document_type="RINGS_INWARD_VOID",
            reference_document_number=inward.document_number,
            partner_vendor_id=inward.vendor_id,
            remarks=f"Reverse rings inward {inward.document_number} ({reason})",
            confirmed_at=datetime.now(UTC),
            confirmed_by_id=user_id,
            created_by_id=user_id,
        )
        self.db.add(transaction)
        await self.db.flush()

        for line, quant, vendor_id, batch in adjustments:
            quant.quantity_on_hand -= line.quantity
            quant.quantity_available = quant.quantity_on_hand - quant.quantity_reserved
            quant.last_movement_at = datetime.now(UTC)
            loc_id = quant.location_id or line.location_id or location.id
            move = StockMove(
                company_id=company_id,
                transaction_id=transaction.id,
                product_id=line.product_id,
                uom_id=line.uom_id,
                source_location_id=loc_id,
                destination_location_id=loc_id,
                quantity=line.quantity,
                vendor_id=vendor_id,
                batch_number=batch,
                unit_cost=line.unit_rate,
                state=MoveState.DONE.value,
                remarks=f"Reverse inward {inward.document_number} heat {batch}",
                created_by_id=user_id,
            )
            self.db.add(move)
            await self.db.flush()
            running = await self.inv_repo.get_latest_running_balance(
                company_id=company_id,
                location_id=loc_id,
                product_id=line.product_id,
                vendor_id=vendor_id,
                batch_number=batch,
            )
            await self.inv_repo.append_ledger_entry(
                company_id=company_id,
                warehouse_id=inward.warehouse_id,
                location_id=loc_id,
                product_id=line.product_id,
                uom_id=line.uom_id,
                transaction_id=transaction.id,
                move_id=move.id,
                entry_type="OUT",
                quantity_delta=-line.quantity,
                running_balance=running - line.quantity,
                vendor_id=vendor_id,
                batch_number=batch,
                unit_cost=line.unit_rate,
                total_value=basic_value(line.quantity, line.unit_rate),
                reference=f"RINGS_INWARD_VOID:{inward.document_number}",
            )

    async def update_pick(
        self,
        pick_id: uuid.UUID,
        payload: RingsPickCreate,
        company_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> RingsDocumentResponse:
        pick = await self.repo.get_by_id(pick_id, company_id)
        if not pick or pick.document_type != RingsDocumentType.PICK.value:
            raise NotFoundException("Pick slip not found")
        if pick.status == RingsDocumentStatus.CANCELLED.value:
            raise ConflictException("Cancelled pick slips cannot be edited")
        if pick.status not in (
            RingsDocumentStatus.DRAFT.value,
            RingsDocumentStatus.POSTED.value,
        ):
            raise ConflictException("Pick slip cannot be edited in its current status")

        was_posted = pick.status == RingsDocumentStatus.POSTED.value
        saved_dispatch = None
        old_outward_id = None
        if was_posted:
            saved_dispatch = RingsDispatchRequest(
                packing_weight=pick.packing_weight,
                supplier_customer_invoice_number=pick.supplier_customer_invoice_number,
                supplier_customer_invoice_date=pick.supplier_customer_invoice_date,
                supplier_invoice_value=pick.supplier_invoice_value,
                po_number=pick.po_number,
                vehicle_number=pick.vehicle_number,
                eway_bill_number=pick.eway_bill_number,
                remarks=pick.remarks,
            )
            outward = await self.repo.find_by_parent(
                pick.id, company_id, RingsDocumentType.OUTWARD.value
            )
            old_outward_id = outward.id if outward else None
            await self._reverse_pick_outbound_stock(pick, company_id, user_id)
            pick.status = RingsDocumentStatus.DRAFT.value
            pick.stock_transaction_id = None
            pick.updated_by_id = user_id
            if outward:
                outward.status = RingsDocumentStatus.CANCELLED.value
                outward.updated_by_id = user_id
            await self.db.flush()

        first_line_vendor = payload.lines[0].vendor_id if payload.lines else None
        primary_vendor_id = payload.vendor_id or first_line_vendor
        vendor = await self._get_vendor(primary_vendor_id, company_id) if primary_vendor_id else None

        workflow = payload.workflow or pick.workflow
        if not workflow:
            workflow = InvoiceWorkflow.JOB_WORK.value

        location = await self._default_location(payload.warehouse_id, company_id)
        lines, ring_mass = await self._build_lines(payload.lines, company_id, location.id, vendor=vendor)
        packing = payload.packing_weight or sum((line.packing_weight or Decimal("0") for line in lines), Decimal("0"))

        await self._reserve_pick_lines(
            lines,
            company_id=company_id,
            warehouse_id=payload.warehouse_id,
            vendor=vendor,
            exclude_pick_id=pick_id,
        )

        first = lines[0]
        invoice_no = (
            (payload.supplier_document_number or first.source_document_number or first.heat_number or "")
            .strip()
        )
        pick.warehouse_id = payload.warehouse_id
        pick.vendor_id = primary_vendor_id
        pick.customer_id = payload.customer_id
        pick.workflow = workflow
        pick.supplier_document_number = invoice_no
        pick.supplier_document_date = payload.supplier_document_date or first.source_document_date
        pick.received_date = payload.received_date or first.received_date
        pick.transporter_name = payload.transporter_name or first.transporter_name
        pick.vehicle_number = payload.vehicle_number
        pick.po_number = payload.po_number
        if "supplier_tax_invoice_number" in payload.model_fields_set or any(
            line.supplier_tax_invoice_number for line in lines
        ):
            pick.supplier_tax_invoice_number = await self._resolve_pick_supplier_tax_invoice(
                company_id,
                payload.supplier_tax_invoice_number,
                lines,
                exclude_challan_id=old_outward_id,
            )
        pick.packing_weight = packing
        pick.gross_weight = (ring_mass + packing).quantize(Decimal("0.001"))
        pick.remarks = payload.remarks
        pick.updated_by_id = user_id
        pick.lines.clear()
        pick.lines = lines
        await self.db.flush()
        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.UPDATE.value,
            module="rings",
            entity_name="RingsDocument",
            entity_id=str(pick.id),
            new_values={"document_number": pick.document_number, "workflow": workflow},
        )
        await self.db.commit()
        if was_posted and saved_dispatch is not None:
            new_outward = await self.dispatch_pick(pick_id, saved_dispatch, company_id, user_id)
            if old_outward_id:
                from app.models.sales_tax_tracking import SalesTaxInvoiceTracking

                tracking = await self.db.scalar(
                    select(SalesTaxInvoiceTracking).where(
                        SalesTaxInvoiceTracking.company_id == company_id,
                        SalesTaxInvoiceTracking.delivery_challan_id == old_outward_id,
                        SalesTaxInvoiceTracking.is_active.is_(True),
                    )
                )
                if tracking:
                    tracking.delivery_challan_id = new_outward.id
                    if pick.supplier_tax_invoice_number:
                        tracking.invoice_number = pick.supplier_tax_invoice_number
                    tracking.updated_by_id = user_id
                    await self.db.commit()
            return new_outward
        saved = await self.repo.get_by_id(pick.id, company_id)
        return self._serialize(saved)

    async def delete_pick(
        self, pick_id: uuid.UUID, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        pick = await self.repo.get_by_id(pick_id, company_id)
        if not pick or pick.document_type != RingsDocumentType.PICK.value:
            raise NotFoundException("Pick slip not found")
        if pick.status == RingsDocumentStatus.CANCELLED.value:
            raise ConflictException("Pick slip is already cancelled")

        if pick.status == RingsDocumentStatus.POSTED.value:
            await self._void_posted_pick(pick, company_id, user_id)
        else:
            pick.status = RingsDocumentStatus.CANCELLED.value
            pick.updated_by_id = user_id

        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.DELETE.value,
            module="rings",
            entity_name="RingsDocument",
            entity_id=str(pick.id),
            new_values={"document_number": pick.document_number, "status": pick.status},
        )
        await self.db.commit()

    async def _reverse_pick_outbound_stock(
        self, pick: RingsDocument, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        from app.core.constants import MoveState, TransactionStatus, TransactionType
        from app.models.inventory import StockMove, StockTransaction

        location = await self._default_location(pick.warehouse_id, company_id)
        trx_number = await SequenceGenerator.get_next_number(
            self.db, document_type="RAD", company_id=company_id
        )
        stock_trx = StockTransaction(
            company_id=company_id,
            warehouse_id=pick.warehouse_id,
            transaction_number=trx_number,
            transaction_type=TransactionType.ADJUSTMENT.value,
            status=TransactionStatus.COMPLETED.value,
            reference_document_type="RINGS_PICK_VOID",
            reference_document_number=pick.document_number,
            partner_vendor_id=pick.vendor_id,
            partner_customer_id=pick.customer_id,
            remarks=f"Return stock for pick {pick.document_number} (edit)",
            confirmed_at=datetime.now(UTC),
            confirmed_by_id=user_id,
            created_by_id=user_id,
        )
        self.db.add(stock_trx)
        await self.db.flush()

        for line in pick.lines:
            line_vendor = line.vendor_id or pick.vendor_id
            if not line_vendor:
                raise ValidationException(f"Supplier missing on heat {line.heat_number}")
            loc_id = line.location_id or location.id
            quant = await self.repo.find_heat_quant(
                company_id=company_id,
                warehouse_id=pick.warehouse_id,
                vendor_id=line_vendor,
                product_id=line.product_id,
                heat_number=line.heat_number,
                for_update=True,
            )
            if not quant:
                quant = await self.inv_repo.get_quant(
                    company_id=company_id,
                    warehouse_id=pick.warehouse_id,
                    location_id=loc_id,
                    product_id=line.product_id,
                    vendor_id=line_vendor,
                    batch_number=line.heat_number,
                    for_update=True,
                )
            if not quant:
                raise ConflictException(
                    f"Cannot adjust pick: stock quant not found for heat {line.heat_number}"
                )
            quant.quantity_on_hand += line.quantity
            quant.quantity_available += line.quantity
            quant.last_movement_at = datetime.now(UTC)

            move = StockMove(
                company_id=company_id,
                transaction_id=stock_trx.id,
                product_id=line.product_id,
                uom_id=line.uom_id,
                source_location_id=loc_id,
                destination_location_id=loc_id,
                quantity=line.quantity,
                vendor_id=line_vendor,
                batch_number=line.heat_number,
                unit_cost=line.unit_rate,
                state=MoveState.DONE.value,
                remarks=f"Return pick {pick.document_number} heat {line.heat_number}",
                created_by_id=user_id,
            )
            self.db.add(move)
            await self.db.flush()
            running = await self.inv_repo.get_latest_running_balance(
                company_id=company_id,
                location_id=loc_id,
                product_id=line.product_id,
                vendor_id=line_vendor,
                batch_number=line.heat_number,
            )
            await self.inv_repo.append_ledger_entry(
                company_id=company_id,
                warehouse_id=pick.warehouse_id,
                location_id=loc_id,
                product_id=line.product_id,
                uom_id=line.uom_id,
                transaction_id=stock_trx.id,
                move_id=move.id,
                entry_type="IN",
                quantity_delta=line.quantity,
                running_balance=running + line.quantity,
                vendor_id=line_vendor,
                batch_number=line.heat_number,
                unit_cost=line.unit_rate,
                total_value=basic_value(line.quantity, line.unit_rate),
                reference=f"RINGS_VOID:{pick.document_number}",
            )

    async def _void_posted_pick(
        self, pick: RingsDocument, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        outward = await self.repo.find_by_parent(
            pick.id, company_id, RingsDocumentType.OUTWARD.value
        )
        await self._reverse_pick_outbound_stock(pick, company_id, user_id)
        pick.status = RingsDocumentStatus.CANCELLED.value
        pick.updated_by_id = user_id
        if outward:
            outward.status = RingsDocumentStatus.CANCELLED.value
            outward.updated_by_id = user_id

    async def dispatch_pick(
        self,
        pick_id: uuid.UUID,
        payload: RingsDispatchRequest,
        company_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> RingsDocumentResponse:
        pick = await self.repo.get_by_id(pick_id, company_id)
        if not pick or pick.document_type != RingsDocumentType.PICK.value:
            raise NotFoundException("Pick slip not found")
        if pick.status != RingsDocumentStatus.DRAFT.value:
            raise ConflictException("Pick slip is not in draft status")

        packing = payload.packing_weight if payload.packing_weight is not None else pick.packing_weight
        ring_mass = sum((ring_weight_total(l.quantity, l.per_ring_weight) for l in pick.lines), Decimal("0"))
        g_weight = (ring_mass + packing).quantize(Decimal("0.001"))

        supplier_inv = payload.supplier_customer_invoice_number or pick.supplier_customer_invoice_number
        if pick.workflow == InvoiceWorkflow.DIRECT_INVOICE.value and not supplier_inv:
            raise ValidationException(
                "Direct Invoice dispatch requires the supplier's customer invoice number. "
                "SLN does not generate a tax invoice.",
                details={"error_code": "SUPPLIER_INVOICE_REQUIRED"},
            )

        location = await self._default_location(pick.warehouse_id, company_id)
        for line in pick.lines:
            line_vendor = line.vendor_id or pick.vendor_id
            quant = await self.repo.find_heat_quant(
                company_id=company_id,
                warehouse_id=pick.warehouse_id,
                vendor_id=line_vendor,
                product_id=line.product_id,
                heat_number=line.heat_number,
                for_update=True,
            )
            if not quant and line.location_id:
                quant = await self.inv_repo.get_quant(
                    company_id=company_id,
                    warehouse_id=pick.warehouse_id,
                    location_id=line.location_id,
                    product_id=line.product_id,
                    vendor_id=line_vendor,
                    batch_number=line.heat_number,
                    for_update=True,
                )
            available = quant.quantity_available if quant else Decimal("0")
            if not quant or available < line.quantity:
                raise ConflictException(
                    f"Insufficient stock for heat {line.heat_number}. "
                    f"Requested {line.quantity}, available {available}",
                    error_code="INSUFFICIENT_STOCK",
                )
            quant.quantity_on_hand -= line.quantity
            quant.quantity_available -= line.quantity
            quant.last_movement_at = datetime.now(UTC)
            line.location_id = quant.location_id

        from app.core.constants import MoveState, TransactionStatus, TransactionType
        from app.models.inventory import StockMove, StockTransaction

        trx_number = await SequenceGenerator.get_next_number(
            self.db, document_type="DEL", company_id=company_id
        )
        stock_trx = StockTransaction(
            company_id=company_id,
            warehouse_id=pick.warehouse_id,
            transaction_number=trx_number,
            transaction_type=TransactionType.DELIVERY.value,
            status=TransactionStatus.COMPLETED.value,
            reference_document_type="RINGS_OUTWARD",
            reference_document_number=pick.document_number,
            partner_vendor_id=pick.vendor_id,
            partner_customer_id=pick.customer_id,
            remarks=f"Rings {pick.workflow} outward from pick {pick.document_number}",
            confirmed_at=datetime.now(UTC),
            confirmed_by_id=user_id,
            created_by_id=user_id,
        )
        self.db.add(stock_trx)
        await self.db.flush()

        for line in pick.lines:
            line_vendor = line.vendor_id or pick.vendor_id
            loc_id = line.location_id or location.id
            move = StockMove(
                company_id=company_id,
                transaction_id=stock_trx.id,
                product_id=line.product_id,
                uom_id=line.uom_id,
                source_location_id=loc_id,
                destination_location_id=loc_id,
                quantity=line.quantity,
                vendor_id=line_vendor,
                batch_number=line.heat_number,
                unit_cost=line.unit_rate,
                state=MoveState.DONE.value,
                remarks=f"Rings outward heat {line.heat_number}",
                created_by_id=user_id,
            )
            self.db.add(move)
            await self.db.flush()
            running = await self.inv_repo.get_latest_running_balance(
                company_id=company_id,
                location_id=loc_id,
                product_id=line.product_id,
                vendor_id=line_vendor,
                batch_number=line.heat_number,
            )
            await self.inv_repo.append_ledger_entry(
                company_id=company_id,
                warehouse_id=pick.warehouse_id,
                location_id=loc_id,
                product_id=line.product_id,
                uom_id=line.uom_id,
                transaction_id=stock_trx.id,
                move_id=move.id,
                entry_type="OUT",
                quantity_delta=-line.quantity,
                running_balance=running - line.quantity,
                vendor_id=line_vendor,
                batch_number=line.heat_number,
                unit_cost=line.unit_rate,
                total_value=basic_value(line.quantity, line.unit_rate),
                reference=f"RINGS:{pick.document_number}",
            )

        out_no = await SequenceGenerator.get_next_number(
            self.db, document_type="ROT", company_id=company_id
        )
        sln_challan = None
        sln_challan_date = None
        if pick.workflow == InvoiceWorkflow.JOB_WORK.value:
            sln_challan = await SequenceGenerator.get_next_number(
                self.db, document_type="RDC", company_id=company_id
            )
            sln_challan_date = date.today()

        supplier_tax_inv = await self._resolve_pick_supplier_tax_invoice(
            company_id,
            payload.supplier_tax_invoice_number or pick.supplier_tax_invoice_number,
            pick.lines,
        )
        outward = RingsDocument(
            company_id=company_id,
            warehouse_id=pick.warehouse_id,
            vendor_id=pick.vendor_id,
            customer_id=pick.customer_id,
            parent_document_id=pick.id,
            stock_transaction_id=stock_trx.id,
            document_number=out_no,
            document_type=RingsDocumentType.OUTWARD.value,
            workflow=pick.workflow,
            status=RingsDocumentStatus.POSTED.value,
            supplier_document_number=pick.supplier_document_number,
            supplier_document_date=pick.supplier_document_date,
            received_date=pick.received_date,
            transporter_name=payload.transporter_name or pick.transporter_name,
            vehicle_number=payload.vehicle_number or pick.vehicle_number,
            eway_bill_number=payload.eway_bill_number,
            po_number=payload.po_number or pick.po_number,
            packing_weight=packing,
            gross_weight=g_weight,
            sln_challan_number=sln_challan,
            sln_challan_date=sln_challan_date,
            supplier_customer_invoice_number=supplier_inv if pick.workflow == InvoiceWorkflow.DIRECT_INVOICE.value else payload.supplier_customer_invoice_number,
            supplier_tax_invoice_number=supplier_tax_inv,
            supplier_customer_invoice_date=payload.supplier_customer_invoice_date,
            supplier_invoice_value=payload.supplier_invoice_value,
            remarks=payload.remarks or pick.remarks,
            created_by_id=user_id,
        )
        outward.lines = [
            RingsDocumentLine(
                product_id=line.product_id,
                uom_id=line.uom_id,
                location_id=line.location_id,
                heat_number=line.heat_number,
                pallet_count=line.pallet_count,
                qty_per_pallet=line.qty_per_pallet,
                box_count=line.box_count,
                qty_per_box=line.qty_per_box,
                quantity=line.quantity,
                unit_rate=line.unit_rate,
                basic_value=line.basic_value,
                per_ring_weight=line.per_ring_weight,
                packing_detail=line.packing_detail,
                supplier_tax_invoice_number=line.supplier_tax_invoice_number,
                source_document_number=line.source_document_number,
                source_document_date=line.source_document_date,
                remarks=line.remarks,
            )
            for line in pick.lines
        ]
        self.db.add(outward)
        pick.status = RingsDocumentStatus.POSTED.value
        pick.stock_transaction_id = stock_trx.id
        pick.sln_challan_number = sln_challan
        pick.sln_challan_date = sln_challan_date
        if supplier_tax_inv:
            pick.supplier_tax_invoice_number = supplier_tax_inv
        await self.db.flush()
        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.POST.value,
            module="rings",
            entity_name="RingsDocument",
            entity_id=str(outward.id),
            new_values={
                "document_number": out_no,
                "sln_challan_number": sln_challan,
                "generates_sln_tax_invoice": False,
            },
        )
        await self.db.commit()
        saved = await self.repo.get_by_id(outward.id, company_id)
        return self._serialize(saved)

    async def list_documents(self, company_id: uuid.UUID, **kwargs) -> tuple[list[RingsDocumentResponse], int]:
        rows, total = await self.repo.list_documents(company_id, **kwargs)
        return [self._serialize(r) for r in rows], total

    async def get_document(self, doc_id: uuid.UUID, company_id: uuid.UUID) -> RingsDocumentResponse:
        doc = await self.repo.get_by_id(doc_id, company_id)
        if not doc:
            raise NotFoundException("Rings document not found")
        created_by_name, updated_by_name = await get_audit_names(
            self.db, doc.created_by_id, doc.updated_by_id
        )
        return self._serialize(doc, created_by=created_by_name, updated_by=updated_by_name)

    async def list_stock(self, company_id: uuid.UUID, vendor_id=None, warehouse_id=None) -> list[RingsStockRow]:
        quants = await self.repo.list_heat_stock(company_id, vendor_id, warehouse_id)
        inward_map = await self.repo.latest_inward_by_heat(company_id, vendor_id)
        today = date.today()
        aggregated: dict[tuple, RingsStockRow] = {}
        for q in quants:
            heat = (q.batch_number or "").strip()
            key = (q.vendor_id, q.product_id, heat)
            if key not in aggregated:
                inward_key = key
                doc_line = inward_map.get(inward_key)
                doc = doc_line[0] if doc_line else None
                line = doc_line[1] if doc_line else None
                rec_date = (doc.received_date if doc else None) or (
                    doc.supplier_document_date if doc else None
                )
                rate = line.unit_rate if line else None
                qty_avail = Decimal("0")
                aggregated[key] = RingsStockRow(
                    vendor_id=q.vendor_id,
                    vendor_name=q.vendor.name if q.vendor else None,
                    product_id=q.product_id,
                    product_sku=q.product.sku if q.product else None,
                    product_name=q.product.name if q.product else None,
                    heat_number=q.batch_number,
                    quantity_on_hand=Decimal("0"),
                    quantity_available=qty_avail,
                    inward_quantity=line.quantity if line else Decimal("0"),
                    per_ring_weight=(
                        line.per_ring_weight if line and line.per_ring_weight is not None
                        else (q.product.net_weight if q.product else None)
                    ),
                    dc_number=doc.supplier_document_number if doc else None,
                    dc_date=doc.supplier_document_date if doc else None,
                    lr_number=doc.lr_number if doc else None,
                    lr_date=doc.lr_date if doc else None,
                    transporter_name=doc.transporter_name if doc else None,
                    received_date=rec_date,
                    total_boxes=int(line.box_count or 0) if line else 0,
                    box_qty_text=box_star_qty(
                        line.box_count, line.qty_per_box, line.pallet_count, line.qty_per_pallet
                    ) if line else None,
                    unit_rate=rate,
                    basic_value=line.basic_value if line else None,
                    age_of_days=(today - rec_date).days if rec_date else None,
                    packing_weight=doc.packing_weight if doc else Decimal("0"),
                    pallet_count=int(line.pallet_count or 0) if line else 0,
                    qty_per_pallet=line.qty_per_pallet if line else Decimal("0"),
                    pallet_qty_text=box_star_qty(
                        0, Decimal("0"), line.pallet_count, line.qty_per_pallet
                    ) if line else None,
                )
            aggregated[key].quantity_on_hand += q.quantity_on_hand
            aggregated[key].quantity_available += q.quantity_available
        reserved = await self.repo.draft_pick_qty_by_heat(company_id, vendor_id)
        for row in aggregated.values():
            held = reserved.get((row.vendor_id, row.product_id, (row.heat_number or "").strip()), Decimal("0"))
            if held:
                row.quantity_available = max(Decimal("0"), row.quantity_available - held)
            if row.inward_quantity <= 0:
                row.inward_quantity = row.quantity_on_hand
            if row.basic_value is None and row.unit_rate is not None:
                row.basic_value = (row.inward_quantity * row.unit_rate).quantize(Decimal("0.01"))
        return list(aggregated.values())

    async def list_picking_stock(
        self, company_id: uuid.UUID, warehouse_id: uuid.UUID,
        vendor_id=None, exclude_pick_id=None,
    ) -> list[RingsStockRow]:
        quants = await self.repo.list_heat_stock(company_id, vendor_id, warehouse_id)
        physical = {}
        quant_by_heat = {}
        for quant in quants:
            key = (quant.vendor_id, quant.product_id, (quant.batch_number or "").strip())
            physical[key] = physical.get(key, Decimal("0")) + quant.quantity_available
            quant_by_heat[key] = quant
        receipts: dict[tuple, RingsStockRow] = {}
        picked: dict[tuple, Decimal] = {}
        draft_by_heat: dict[tuple, Decimal] = {}
        lines = await self.repo.picking_challan_lines(company_id, warehouse_id, vendor_id, exclude_pick_id)
        for doc, line in lines:
            is_inward = doc.document_type == "INWARD"
            heat = (line.heat_number or "").strip()
            if is_inward and not heat:
                heat = f"OPEN-{doc.document_number.replace('/', '-')}-{str(line.id)[:8]}"
            stock_key = (line.vendor_id or doc.vendor_id, line.product_id, heat)
            challan = (line.source_document_number or doc.supplier_document_number or "").strip()
            key = (*stock_key, challan)
            if not is_inward:
                picked[key] = picked.get(key, Decimal("0")) + line.quantity
                if doc.status == "DRAFT":
                    draft_by_heat[stock_key] = draft_by_heat.get(stock_key, Decimal("0")) + line.quantity
                continue
            if stock_key not in physical or not challan:
                continue
            if key not in receipts:
                quant = quant_by_heat[stock_key]
                receipts[key] = RingsStockRow(
                    vendor_id=stock_key[0], vendor_name=quant.vendor.name if quant.vendor else None,
                    product_id=line.product_id, product_sku=quant.product.sku if quant.product else None,
                    product_name=quant.product.name if quant.product else None, heat_number=heat,
                    quantity_on_hand=Decimal("0"), quantity_available=Decimal("0"), inward_quantity=Decimal("0"),
                    dc_number=challan, dc_date=line.source_document_date or doc.supplier_document_date,
                    received_date=line.received_date or doc.received_date,
                    transporter_name=line.transporter_name or doc.transporter_name,
                    lr_number=line.lr_number or doc.lr_number, lr_date=line.lr_date or doc.lr_date,
                    remarks=line.remarks,
                    unit_rate=line.unit_rate, per_ring_weight=line.per_ring_weight,
                    qty_per_pallet=line.qty_per_pallet,
                )
            row = receipts[key]
            row.inward_quantity += line.quantity
            row.pallet_count += int(line.pallet_count or 0)
            row.total_boxes += int(line.box_count or 0)
            box_detail = box_star_qty(line.box_count, line.qty_per_box, 0, 0)
            if box_detail:
                row.box_qty_text = " + ".join(filter(None, (row.box_qty_text, box_detail)))
            pallet_detail = box_star_qty(0, Decimal("0"), line.pallet_count, line.qty_per_pallet)
            if pallet_detail:
                row.pallet_qty_text = " + ".join(filter(None, (row.pallet_qty_text, pallet_detail)))

        available_by_heat = {
            key: max(Decimal("0"), quantity - draft_by_heat.get(key, Decimal("0")))
            for key, quantity in physical.items()
        }
        result = []
        # Prioritize newer receipts when older deductions have no matching challan.
        for key, row in receipts.items():
            stock_key = key[:-1]
            remaining = max(Decimal("0"), row.inward_quantity - picked.get(key, Decimal("0")))
            quantity = min(remaining, available_by_heat[stock_key])
            if quantity > 0:
                available_by_heat[stock_key] -= quantity
                row.quantity_on_hand = quantity
                row.quantity_available = quantity
                result.append(row)
        return result

    async def day_close(
        self, company_id: uuid.UUID, as_of: date, vendor_id=None
    ) -> list[RingsDayCloseRow]:
        rows = await self.repo.day_close_rows(company_id, as_of, vendor_id)
        return [RingsDayCloseRow(**r) for r in rows]

    async def sales_statement(
        self,
        company_id: uuid.UUID,
        vendor_id=None,
        workflow: str | None = None,
        customer_id=None,
    ) -> list[RingsSalesRow]:
        rows, _ = await self.repo.list_documents(
            company_id,
            document_type=RingsDocumentType.OUTWARD.value,
            vendor_id=vendor_id,
            workflow=workflow,
            status=RingsDocumentStatus.POSTED.value,
            page=1,
            page_size=500,
        )
        from app.models.sales_tax_tracking import SalesTaxInvoiceTracking
        tracking_rows = list((await self.db.scalars(select(SalesTaxInvoiceTracking).where(SalesTaxInvoiceTracking.company_id == company_id, SalesTaxInvoiceTracking.is_active.is_(True)))).all())
        tracking_by_challan = {row.delivery_challan_id: row for row in tracking_rows}
        supplier_types = list((await self.db.scalars(select(RingsSupplierType).where(
            RingsSupplierType.company_id == company_id,
            RingsSupplierType.is_active.is_(True),
        ))).all())
        master_rates: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
        product_master_rates: dict[uuid.UUID, Decimal] = {}
        for st in supplier_types:
            if st.unit_rate is not None and st.unit_rate > 0:
                master_rates[(st.vendor_id, st.product_id)] = st.unit_rate
                product_master_rates.setdefault(st.product_id, st.unit_rate)
        supplier_references = await self._supplier_challan_references(rows, company_id)
        result: list[RingsSalesRow] = []
        for doc in rows:
            if customer_id and doc.customer_id != customer_id:
                continue
            tracking = tracking_by_challan.get(doc.id)
            prices = (tracking.product_prices or {}) if tracking else {}
            for index, line in enumerate(doc.lines or []):
                price = prices.get(str(line.product_id))
                raw_inv_rate = price.get("unit_rate") if isinstance(price, dict) else None
                invoice_rate = (
                    Decimal(str(raw_inv_rate))
                    if raw_inv_rate not in (None, "")
                    else None
                )
                vendor_key = line.vendor_id or doc.vendor_id
                master_rate = (
                    master_rates.get((vendor_key, line.product_id))
                    if vendor_key
                    else None
                ) or product_master_rates.get(line.product_id)
                line_rate = line.unit_rate if (line.unit_rate is not None and line.unit_rate > 0) else None
                if getattr(line, "is_rate_overridden", False):
                    unit_rate = line.unit_rate
                else:
                    unit_rate = (
                        invoice_rate
                        if invoice_rate is not None
                        else (master_rate if master_rate is not None else line_rate)
                    )
                basic = basic_value(line.quantity, unit_rate) if unit_rate is not None else None
                tax_amt = tracking.tax_amount if tracking and index == 0 else None
                inv_val = (
                    ((basic or Decimal("0")) + (tax_amt or Decimal("0"))).quantize(Decimal("0.01"))
                    if (basic is not None or tax_amt is not None)
                    else None
                )
                line_gross = (
                    (line.quantity or 0) * (line.per_ring_weight or 0) + (doc.packing_weight or 0)
                ).quantize(Decimal("0.001"))
                result.append(
                    RingsSalesRow(
                        id=doc.id,
                        line_id=line.id,
                        product_id=line.product_id,
                        document_number=doc.document_number,
                        workflow=doc.workflow,
                        vendor_id=doc.vendor_id,
                        vendor_name=doc.vendor.name if doc.vendor else None,
                        customer_id=doc.customer_id,
                        customer_name=doc.customer.name if doc.customer else None,
                        product_sku=line.product.sku if line.product else None,
                        heat_number=line.heat_number,
                        supplier_document_number=supplier_references[line.id][0],
                        challan_date=supplier_references[line.id][1],
                        transporter_name=doc.transporter_name,
                        sln_challan_number=doc.sln_challan_number,
                        supplier_customer_invoice_number=doc.supplier_customer_invoice_number,
                        invoice_date=doc.supplier_customer_invoice_date,
                        po_number=doc.po_number,
                        pallet_count=line.pallet_count or 0,
                        box_count=line.box_count or 0,
                        quantity=line.quantity,
                        unit_rate=unit_rate,
                        basic_value=basic,
                        igst_amount=tax_amt,
                        invoice_value=inv_val,
                        packing_weight=doc.packing_weight,
                        per_ring_weight=line.per_ring_weight,
                        line_gross_weight=line_gross,
                        gross_weight=doc.gross_weight,
                        dispatch_date=doc.sln_challan_date or doc.created_at.date(),
                        sales_tax_invoice_number=tracking.invoice_number if tracking else (getattr(line, "supplier_tax_invoice_number", None) or doc.supplier_tax_invoice_number),
                        sales_tax_tracking_id=tracking.id if tracking else None,
                        sales_tax_invoice_date=tracking.invoice_date if tracking else None,
                        sales_tax_invoice_amount=tracking.invoice_amount if tracking else None,
                        sales_tax_tracking_status="RECEIVED" if tracking else "PENDING",
                        sales_tax_invoice_remarks=tracking.remarks if tracking else doc.pending_invoice_remark,
                        sales_tax_packing_weight=tracking.packing_weight if tracking else None,
                        sales_tax_gross_weight=tracking.gross_weight if tracking else None,
                        sales_tax_eway_bill_number=tracking.eway_bill_number if tracking else None,
                        sales_tax_ackn_copies_status=tracking.ackn_copies_status if tracking else None,
                    )
                )
        return result

    async def update_sales_line_rate(
        self,
        doc_id: uuid.UUID,
        line_id: uuid.UUID,
        unit_rate: Decimal,
        company_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> RingsSalesRow:
        """Update the unit rate on a posted outward line and return its refreshed sales row."""
        from app.models.sales_tax_tracking import SalesTaxInvoiceTracking

        doc = await self.repo.get_by_id(doc_id, company_id)
        if (
            not doc
            or doc.document_type != RingsDocumentType.OUTWARD.value
            or doc.status != RingsDocumentStatus.POSTED.value
        ):
            raise NotFoundException("Posted outward dispatch not found")

        target_line = next((line for line in doc.lines if line.id == line_id), None)
        if not target_line:
            raise NotFoundException("Dispatch line not found")

        new_rate = Decimal(str(unit_rate)).quantize(Decimal("0.0001"))
        new_basic = basic_value(target_line.quantity, new_rate)
        old_rate = target_line.unit_rate

        target_line.unit_rate = new_rate
        target_line.basic_value = new_basic
        target_line.is_rate_overridden = True
        doc.updated_by_id = user_id

        tracking = await self.db.scalar(
            select(SalesTaxInvoiceTracking).where(
                SalesTaxInvoiceTracking.company_id == company_id,
                SalesTaxInvoiceTracking.delivery_challan_id == doc.id,
                SalesTaxInvoiceTracking.is_active.is_(True),
            )
        )
        if tracking and isinstance(tracking.product_prices, dict):
            product_key = str(target_line.product_id)
            same_product_lines = [
                line for line in doc.lines if line.product_id == target_line.product_id
            ]
            if product_key in tracking.product_prices and len(same_product_lines) == 1:
                updated_prices = dict(tracking.product_prices)
                updated_prices[product_key] = {
                    "unit_rate": str(new_rate),
                    "basic_value": str(new_basic),
                }
                tracking.product_prices = updated_prices
                tracking.updated_by_id = user_id

        await log_audit(
            db=self.db,
            user_id=user_id,
            company_id=company_id,
            action=AuditAction.UPDATE.value,
            module="rings",
            entity_name="RingsDocumentLine",
            entity_id=str(target_line.id),
            old_values={"unit_rate": str(old_rate) if old_rate is not None else None},
            new_values={
                "unit_rate": str(new_rate),
                "basic_value": str(new_basic),
                "document_id": str(doc.id),
            },
        )
        await self.db.commit()

        rows = await self.sales_statement(company_id)
        updated_row = next((row for row in rows if row.line_id == line_id), None)
        if not updated_row:
            raise NotFoundException("Updated sales row not found")
        return updated_row

    async def _supplier_challan_references(self, documents, company_id):
        parent_ids = {doc.parent_document_id for doc in documents if doc.parent_document_id}
        parents = {}
        if parent_ids:
            result = await self.db.scalars(select(RingsDocument).where(
                RingsDocument.company_id == company_id,
                RingsDocument.id.in_(parent_ids),
                RingsDocument.document_type == RingsDocumentType.PICK.value,
            ))
            parents = {doc.id: doc for doc in result.all()}

        def clean(number, heat):
            number = (number or "").strip()
            if number.upper().startswith(("SEED-", "OPEN-")) or number.casefold() == (heat or "").strip().casefold():
                return ""
            return number

        references = {}
        for doc in documents:
            parent = parents.get(doc.parent_document_id)
            for line in doc.lines:
                number = clean(line.source_document_number, line.heat_number)
                source_date = line.source_document_date if number else None
                if not number and parent:
                    candidates = {
                        (candidate_number, candidate.source_document_date)
                        for candidate in parent.lines
                        if candidate.product_id == line.product_id
                        and candidate.heat_number == line.heat_number
                        and candidate.location_id == line.location_id
                        and (candidate_number := clean(candidate.source_document_number, candidate.heat_number))
                    }
                    if len(candidates) == 1:
                        number, source_date = candidates.pop()
                    elif candidates:
                        references[line.id] = ("", None)
                        continue
                header_number = clean(doc.supplier_document_number, line.heat_number)
                if not number:
                    number = header_number
                if not source_date and number and number == header_number:
                    source_date = doc.supplier_document_date
                references[line.id] = (number, source_date)
        return references

    async def _load_company(self, company_id: uuid.UUID) -> Company | None:
        return (await self.db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()

    async def build_challan_pdf(
        self, doc_id: uuid.UUID, company_id: uuid.UUID
    ) -> tuple[bytes, str]:
        from app.modules.rings.challan_pdf import generate_sln_supplier_challan_pdf

        doc = await self.repo.get_by_id(doc_id, company_id)
        if not doc:
            raise NotFoundException("Rings document not found")
        if doc.document_type not in (
            RingsDocumentType.OUTWARD.value,
            RingsDocumentType.PICK.value,
        ):
            raise ValidationException("SLN delivery challan is only for pick / outward documents")
        if doc.workflow != InvoiceWorkflow.JOB_WORK.value:
            raise ValidationException(
                "Direct Invoice suppliers do not get an SLN delivery challan. "
                "The supplier tax invoice travels with the material."
            )
        if doc.document_type == RingsDocumentType.PICK.value and doc.status != RingsDocumentStatus.POSTED.value:
            raise ValidationException("Dispatch the pick slip first to generate the SLN delivery challan")
        company = await self._load_company(company_id)
        pdf = generate_sln_supplier_challan_pdf(doc, company, await self._supplier_challan_references([doc], company_id))
        number = (doc.sln_challan_number or doc.document_number).replace("/", "-")
        buyer = (doc.customer.name if doc.customer else "buyer").replace(" ", "-")[:40]
        return pdf, f"sln-to-supplier-challan-{buyer}-{number}.pdf"

    async def build_pick_pdf(
        self, doc_id: uuid.UUID, company_id: uuid.UUID
    ) -> tuple[bytes, str]:
        from app.modules.rings.pick_pdf import generate_pick_slip_pdf

        doc = await self._require_pick_document(doc_id, company_id)
        company = await self._load_company(company_id)
        pdf = generate_pick_slip_pdf(doc, company)
        safe = (doc.document_number or "pick").replace("/", "-")
        return pdf, f"rings-pick-slip-{safe}.pdf"

    async def build_pick_excel(
        self, doc_id: uuid.UUID, company_id: uuid.UUID
    ) -> tuple[bytes, str]:
        from app.modules.rings.pick_excel import generate_pick_slip_xlsx

        doc = await self._require_pick_document(doc_id, company_id)
        xlsx = generate_pick_slip_xlsx(doc)
        safe = (doc.document_number or "pick").replace("/", "-")
        return xlsx, f"rings-pick-slip-{safe}.xlsx"

    async def _challan_invoice_remarks(self, documents, company_id):
        from app.models.sales_tax_tracking import SalesTaxInvoiceTracking

        doc_ids = [doc.id for doc in documents]
        tracking = await self.db.execute(select(
            SalesTaxInvoiceTracking.delivery_challan_id,
            SalesTaxInvoiceTracking.remarks,
        ).where(
            SalesTaxInvoiceTracking.company_id == company_id,
            SalesTaxInvoiceTracking.delivery_challan_id.in_(doc_ids),
            SalesTaxInvoiceTracking.is_active.is_(True),
        ))
        by_challan = {row.delivery_challan_id: row.remarks for row in tracking}
        return {doc.id: by_challan.get(doc.id, doc.pending_invoice_remark) for doc in documents}

    async def build_challan_excel(
        self, doc_id: uuid.UUID, company_id: uuid.UUID
    ) -> tuple[bytes, str]:
        from app.modules.rings.challan_excel import generate_sln_challan_xlsx

        doc = await self.repo.get_by_id(doc_id, company_id)
        if not doc:
            raise NotFoundException("Rings document not found")
        if doc.document_type not in (
            RingsDocumentType.OUTWARD.value,
            RingsDocumentType.PICK.value,
        ):
            raise ValidationException("SLN delivery challan is only for pick / outward documents")
        if doc.workflow != InvoiceWorkflow.JOB_WORK.value:
            raise ValidationException(
                "Direct Invoice suppliers do not get an SLN delivery challan. "
                "The supplier tax invoice travels with the material."
            )
        if doc.document_type == RingsDocumentType.PICK.value and doc.status != RingsDocumentStatus.POSTED.value:
            raise ValidationException("Dispatch the pick slip first to generate the SLN delivery challan")
        company = await self._load_company(company_id)
        references = await self._supplier_challan_references([doc], company_id)
        remarks = await self._challan_invoice_remarks([doc], company_id)
        xlsx = generate_sln_challan_xlsx(doc, company, references, remarks)
        number = (doc.sln_challan_number or doc.document_number).replace("/", "-")
        return xlsx, f"sln-to-supplier-challan-{number}.xlsx"

    async def build_challan_register_excel(
        self,
        company_id: uuid.UUID,
        vendor_id=None,
        customer_id=None,
    ) -> tuple[bytes, str]:
        from app.modules.rings.challan_excel import generate_sln_challan_register_xlsx

        rows, _ = await self.repo.list_documents(
            company_id,
            document_type=RingsDocumentType.OUTWARD.value,
            vendor_id=vendor_id,
            workflow=InvoiceWorkflow.JOB_WORK.value,
            status=RingsDocumentStatus.POSTED.value,
            page=1,
            page_size=200,
        )
        docs = [item for item in rows if not customer_id or item.customer_id == customer_id]
        if not docs:
            raise ValidationException("No Job Work SLN delivery challans found")
        company = await self._load_company(company_id)
        references = await self._supplier_challan_references(docs, company_id)
        remarks = await self._challan_invoice_remarks(docs, company_id)
        return generate_sln_challan_register_xlsx(docs, company, references, remarks), "sln-to-supplier-challans.xlsx"

    async def build_pick_register_excel(
        self, company_id: uuid.UUID, vendor_id=None
    ) -> tuple[bytes, str]:
        from app.modules.rings.pick_excel import generate_pick_register_xlsx

        rows, _ = await self.repo.list_documents(
            company_id,
            document_type=RingsDocumentType.PICK.value,
            vendor_id=vendor_id,
            page=1,
            page_size=200,
        )
        if not rows:
            raise ValidationException("No pick slips found")
        return generate_pick_register_xlsx(rows), "rings-picking-list.xlsx"

    async def build_pick_register_pdf(
        self, company_id: uuid.UUID, vendor_id=None
    ) -> tuple[bytes, str]:
        from app.modules.rings.pick_pdf import generate_pick_register_pdf

        rows, _ = await self.repo.list_documents(
            company_id,
            document_type=RingsDocumentType.PICK.value,
            vendor_id=vendor_id,
            page=1,
            page_size=200,
        )
        if not rows:
            raise ValidationException("No pick slips found")
        company = await self._load_company(company_id)
        return generate_pick_register_pdf(rows, company), "rings-picking-list.pdf"

    async def _require_pick_document(
        self, doc_id: uuid.UUID, company_id: uuid.UUID
    ) -> RingsDocument:
        doc = await self.repo.get_by_id(doc_id, company_id)
        if not doc:
            raise NotFoundException("Rings document not found")
        if doc.document_type not in (
            RingsDocumentType.PICK.value,
            RingsDocumentType.OUTWARD.value,
        ):
            raise ValidationException("Picking list is only for pick / outward documents")
        return doc

    async def build_sales_pdf(
        self,
        company_id: uuid.UUID,
        vendor_id=None,
        workflow: str | None = None,
        customer_id=None,
    ) -> tuple[bytes, str]:
        from app.modules.rings.sales_pdf import generate_sales_statement_pdf

        rows = await self.sales_statement(company_id, vendor_id, workflow, customer_id)
        company = await self._load_company(company_id)
        vendor = None
        if vendor_id:
            vendor = await self._get_vendor(vendor_id, company_id)
        pdf = generate_sales_statement_pdf(rows, company, vendor, workflow)
        return pdf, "rings-sales-statement.pdf"

    async def build_buyer_challan_register_pdf(
        self,
        company_id: uuid.UUID,
        vendor_id=None,
        customer_id=None,
    ) -> tuple[bytes, str]:
        import fitz

        from app.modules.rings.challan_pdf import generate_sln_supplier_challan_pdf

        rows, _ = await self.repo.list_documents(
            company_id,
            document_type=RingsDocumentType.OUTWARD.value,
            vendor_id=vendor_id,
            workflow=InvoiceWorkflow.JOB_WORK.value,
            status=RingsDocumentStatus.POSTED.value,
            page=1,
            page_size=200,
        )
        docs = [d for d in rows if not customer_id or d.customer_id == customer_id]
        if not docs:
            from app.modules.rings.pdf_common import write

            empty = fitz.open()
            page = empty.new_page(width=595, height=842)
            write(page, 40, 50, "SLN to Supplier Delivery Challans", bold=True, size=14)
            write(
                page,
                40,
                80,
                "No Job Work SLN delivery challans found for this buyer yet.",
                size=9,
            )
            write(
                page,
                40,
                98,
                "Dispatch a Job Work pick slip first. Direct Invoice does not use an SLN challan.",
                size=8,
            )
            return empty.tobytes(), "sln-to-supplier-challans-empty.pdf"
        company = await self._load_company(company_id)
        merged = fitz.open()
        references = await self._supplier_challan_references(docs, company_id)
        for item in docs:
            part = fitz.open(stream=generate_sln_supplier_challan_pdf(item, company, references), filetype="pdf")
            merged.insert_pdf(part)
            part.close()
        buyer = "all-buyers"
        if customer_id and docs[0].customer:
            buyer = docs[0].customer.name.replace(" ", "-")[:40]
        return merged.tobytes(), f"sln-to-supplier-challans-{buyer}.pdf"
