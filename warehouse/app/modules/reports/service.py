import uuid
from decimal import Decimal
from typing import List, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PaginationParamsfrom app.modules.inventory.repository import InventoryRepository
from app.modules.reports.repository import ReportingRepository
from app.modules.reports.schemas import (
    VehicleMovementRow,
    VehicleReportFilter,
    CurrentStockRow, 
    InventoryReportFilter, 
    JobWorkReportFilter, 
    JobWorkRegisterRow,
    VendorStockRow,
    SalesReportRow,
    InvoiceReportFilter,
    InwardSummaryRow,
    OutwardSummaryRow,
    VendorReportFilter,
    VendorStatementRow
)

class ReportingService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = ReportingRepository(db)

    async def get_current_stock_report(
        self, 
        company_id: uuid.UUID, 
        filters: InventoryReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[CurrentStockRow], int]:
        """Generate Current Stock report with flattened entities."""
        quants = await self.repo.get_current_stock_report(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_current_stock_report(company_id, filters)        movement_totals = await self.repo.get_rings_stock_movement_totals(company_id)

        rows = []
        challans = await InventoryRepository(self.db).get_quant_challan_numbers([q.id for q in quants])        for q in quants:
            rows.append(CurrentStockRow(
                product_code=q.product.sku,                challan_number=challans.get(q.id),                ring_weight=q.product.net_weight or None,
                product_name=q.product.name,
                category_name=q.product.category.name if q.product.category else None,
                uom_code=q.product.uom.code,
                warehouse_name=q.warehouse.name,
                location_code=q.location.code,
                vendor_name=q.vendor.name if q.vendor else None,
                batch_number=q.batch_number,
                quantity_on_hand=q.quantity_on_hand,
                quantity_reserved=q.quantity_reserved,
                quantity_available=q.quantity_available,                received_qty=movement_totals.get(                    (q.product_id, (q.batch_number or "").strip()), {}                ).get("received_qty", 0),                dispatched_qty=movement_totals.get(                    (q.product_id, (q.batch_number or "").strip()), {}                ).get("dispatched_qty", 0)
            ))
        
        return rows, total

    async def get_job_work_register(
        self,
        company_id: uuid.UUID,
        filters: JobWorkReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[JobWorkRegisterRow], int]:
        """Generate Job Work Register with calculated balances."""
        data = await self.repo.get_job_work_register(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_job_work_register(company_id, filters)

        rows = []
        for item in data:
            # Calculate balance: Issued - Received - Wastage - Scrap
            # (Note: balance here means what is still with the Jobber)
            issued = item["issued_qty"]
            received = item["received_qty"]
            wastage = item["wastage_qty"]
            scrap = item["scrap_qty"]
            balance = issued - received - wastage - scrap

            rows.append(JobWorkRegisterRow(
                job_work_number=item["job_work_number"],
                issue_date=item["issue_date"],
                vendor_name=item["vendor_name"],
                product_name=item["product_name"],
                uom_code=item["uom_code"],
                ordered_qty=item["ordered_qty"],
                issued_qty=issued,
                received_qty=received,
                wastage_qty=wastage,
                scrap_qty=scrap,
                balance_qty=balance,
                status=item["status"]
            ))

        return rows, total

    async def get_vendor_stock_report(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[VendorStockRow], int]:
        """Generate Vendor Stock summary report."""
        data = await self.repo.get_vendor_stock_report(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_vendor_stock_report(company_id, filters)

        rows = []
        for item in data:
            rows.append(VendorStockRow(
                vendor_name=item["vendor_name"],
                product_code=item["product_code"],
                product_name=item["product_name"],
                uom_code=item["uom_code"],
                quantity_on_hand=item["quantity_on_hand"],
                quantity_reserved=item["quantity_reserved"],
                quantity_available=item["quantity_available"]
            ))

        return rows, total

    async def get_sales_report(
        self,
        company_id: uuid.UUID,
        filters: InvoiceReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[SalesReportRow], int]:
        """Generate Sales Report (Invoices)."""
        data = await self.repo.get_sales_report(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_sales_report(company_id, filters)

        rows = []
        for item in data:
            rows.append(SalesReportRow(
                invoice_number=item["invoice_number"],
                invoice_date=item["invoice_date"],
                customer_name=item["customer_name"],
                taxable_value=item["taxable_value"],
                cgst_amount=item["cgst_amount"],
                sgst_amount=item["sgst_amount"],
                igst_amount=item["igst_amount"],
                total_amount=item["total_amount"],
                status=item["status"]
            ))

        return rows, total

    async def get_inward_summary(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[InwardSummaryRow], int]:
        """Generate Inward Summary report."""
        data = await self.repo.get_inward_summary(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_inward_summary(company_id, filters)

        # Keep every field produced by the repository.  Rebuilding this model        # with only the basic table columns silently replaced all Excel-only        # inward metadata (pallets, boxes, rate, weights, challan, etc.) with        # schema defaults.        rows = [InwardSummaryRow(**item) for item in data]

        return rows, total

    async def get_outward_summary(
        self,
        company_id: uuid.UUID,
        filters: InventoryReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[OutwardSummaryRow], int]:
        """Generate Outward Summary report."""
        data = await self.repo.get_outward_summary(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_outward_summary(company_id, filters)

        rows = []
        for item in data:
            rows.append(OutwardSummaryRow(
                dispatch_number=item["dispatch_number"],
                dispatch_date=item["dispatch_date"],
                customer_name=item["customer_name"],
                vendor_name=item["vendor_name"],
                product_code=item["product_code"],
                product_name=item["product_name"],
                uom_code=item["uom_code"],
                dispatched_qty=item["dispatched_qty"],                supplier_challan_number=item.get("supplier_challan_number"),                supplier_challan_date=item.get("supplier_challan_date"),                challan_date=item.get("challan_date"),                ring_weight=item.get("ring_weight"),
                status=item["status"],
                transporter_name=item["transporter_name"],
                vehicle_number=item["vehicle_number"],                driver_name=item.get("driver_name"),                driver_phone=item.get("driver_phone"),                lr_number=item.get("lr_number"),                eway_bill_number=item.get("eway_bill_number"),                sln_challan_number=item.get("sln_challan_number"),                supplier_invoice_number=item.get("supplier_invoice_number"),                po_number=item.get("po_number"),                rate=item.get("rate") or 0,
            ))

        return rows, total

    async def get_vendor_statement(
        self,
        company_id: uuid.UUID,
        filters: VendorReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[VendorStatementRow], int]:
        """Generate Vendor Statement report with running balance."""
        data = await self.repo.get_vendor_statement(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_vendor_statement(company_id, filters)

        rows = []
        running_balance = Decimal("0.0000")
        
        # Note: Pagination might make running balance tricky if we don't calculate from start
        # For now, we'll assume the balance starts from 0 for this page or the user expects full report.
        # In a real system, we'd calculate opening balance first.
        
        for item in data:
            debit = item["debit"]
            credit = item["credit"]
            running_balance += (credit - debit)
            
            rows.append(VendorStatementRow(
                date=item["date"],
                reference=item["reference"],
                description=item["description"],
                debit=debit,
                credit=credit,
                balance=running_balance
            ))

        return rows, total


    async def get_vehicle_movement_report(
        self,
        company_id: uuid.UUID,
        filters: VehicleReportFilter,
        pagination: PaginationParams
    ) -> Tuple[List[VehicleMovementRow], int]:
        """Generate Vehicle Movement report."""
        data = await self.repo.get_vehicle_movement_report(
            company_id=company_id,
            filters=filters,
            skip=pagination.offset,
            limit=pagination.limit
        )
        total = await self.repo.count_vehicle_movement_report(company_id, filters)

        rows = []
        for item in data:
            rows.append(VehicleMovementRow(
                id=item["id"],
                vehicle_number=item["vehicle_number"],
                vehicle_type=item.get("vehicle_type", "Truck"),
                transporter_name=item["transporter_name"],
                driver_name=item["driver_name"],
                driver_phone=item["driver_phone"],
                movement_type=item["movement_type"],
                reference_number=item["reference_number"],                challan_number=item.get("challan_number"),                basic_value=item.get("basic_value"),                packing_weight=item.get("packing_weight"),
                destination=item["destination"],
                party_name=item.get("party_name"),
                vendor_name=item.get("vendor_name"),
                customer_name=item.get("customer_name"),
                material_summary=item["material_summary"],
                dispatched_qty=item["dispatched_qty"],
                uom_code=item["uom_code"],
                movement_date=item["movement_date"],
                status=item["status"],
                lr_number=item["lr_number"],
                eway_bill_number=item["eway_bill_number"]
            ))

        return rows, total
