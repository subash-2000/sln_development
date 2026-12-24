import sys
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.exceptions import ConflictException
from app.modules.rings.service import RingsService
from app.modules.sales_tax_tracking.router import TrackingCreate, TrackingUpdate, create, update_details


@pytest.mark.asyncio
async def test_ensure_unique_supplier_tax_invoice_allows_empty_and_rejects_duplicate():
    company_id = uuid.uuid4()
    db = AsyncMock()
    service = RingsService(db)

    assert await service._ensure_unique_supplier_tax_invoice(company_id, None) is None
    assert await service._ensure_unique_supplier_tax_invoice(company_id, "   ") is None

    db.scalar = AsyncMock(return_value=None)
    assert await service._ensure_unique_supplier_tax_invoice(company_id, " INV-101 ") == "INV-101"

    db.scalar = AsyncMock(return_value=uuid.uuid4())
    with pytest.raises(ConflictException):
        await service._ensure_unique_supplier_tax_invoice(company_id, "INV-101")


@pytest.mark.asyncio
async def test_resolve_pick_supplier_tax_invoice_supports_per_line_and_shared_invoices():
    company_id = uuid.uuid4()
    db = AsyncMock()
    db.scalar = AsyncMock(return_value=None)
    service = RingsService(db)

    # Different invoices per line, no header invoice -> aggregates distinct line invoices
    lines = [
        SimpleNamespace(supplier_tax_invoice_number=" INV-101 "),
        SimpleNamespace(supplier_tax_invoice_number="INV-102"),
        SimpleNamespace(supplier_tax_invoice_number="INV-101"),
    ]
    resolved = await service._resolve_pick_supplier_tax_invoice(company_id, None, lines)
    assert resolved == "INV-101, INV-102"
    assert lines[0].supplier_tax_invoice_number == "INV-101"

    # Blank everywhere -> optional None
    blank_lines = [SimpleNamespace(supplier_tax_invoice_number="   ")]
    assert await service._resolve_pick_supplier_tax_invoice(company_id, "", blank_lines) is None


@pytest.mark.asyncio
async def test_sales_tax_tracking_create_and_update_sync_dispatch_and_pick_invoice():
    company_id = uuid.uuid4()
    user_id = uuid.uuid4()
    vendor_id = uuid.uuid4()
    customer_id = uuid.uuid4()
    pick_id = uuid.uuid4()
    dispatch_id = uuid.uuid4()

    parent_pick = SimpleNamespace(
        id=pick_id,
        supplier_tax_invoice_number=None,
    )
    dispatch = SimpleNamespace(
        id=dispatch_id,
        company_id=company_id,
        vendor_id=vendor_id,
        customer_id=customer_id,
        parent_document_id=pick_id,
        vendor=SimpleNamespace(name="Aashita"),
        customer=SimpleNamespace(name="SKF India"),
        document_number="ROT-1",
        sln_challan_number="RDC-1",
        sln_challan_date=date(2026, 12, 23),
        supplier_customer_invoice_date=None,
        updated_at=None,
        vehicle_number="KA05",
        supplier_tax_invoice_number=None,
        pending_invoice_remark=None,
        lines=[],
    )

    db = AsyncMock()
    db.add = lambda *args, **kwargs: None
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    # create(): 1st scalar -> existing tracking for challan (None), 2nd -> duplicate invoice (None), 3rd -> parent_pick
    db.scalar = AsyncMock(side_effect=[None, None, parent_pick])

    # Patch get_dispatch in router module
    import app.modules.sales_tax_tracking.router as stt_router

    orig_get_dispatch = stt_router.get_dispatch
    stt_router.get_dispatch = AsyncMock(return_value=dispatch)
    try:
        context = SimpleNamespace(company_id=company_id)
        user = SimpleNamespace(id=user_id)
        payload = TrackingCreate(
            delivery_challan_id=dispatch_id,
            invoice_number="AE-2627-900",
            invoice_date=date(2026, 12, 23),
            invoice_amount=Decimal("1000.00"),
            tax_amount=Decimal("180.00"),
        )
        await create(payload=payload, context=context, user=user, db=db)

        assert dispatch.supplier_tax_invoice_number == "AE-2627-900"
        assert parent_pick.supplier_tax_invoice_number == "AE-2627-900"

        tracking_row = SimpleNamespace(
            id=uuid.uuid4(),
            delivery_challan_id=dispatch_id,
            invoice_number="AE-2627-900",
            invoice_date=date(2026, 12, 23),
            invoice_amount=Decimal("1000.00"),
            tax_amount=Decimal("180.00"),
            remarks=None,
            packing_weight=None,
            gross_weight=None,
            eway_bill_number=None,
            ackn_copies_status=None,
            attachment_path=None,
            product_prices={},
            updated_by_id=None,
        )
        # update_details(): 1st scalar -> tracking row, 2nd -> duplicate invoice (None), 3rd -> parent_pick
        db.scalar = AsyncMock(side_effect=[tracking_row, None, parent_pick])
        await update_details(
            tracking_id=tracking_row.id,
            payload=TrackingUpdate(invoice_number="AE-2627-901"),
            context=context,
            user=user,
            db=db,
        )
        assert dispatch.supplier_tax_invoice_number == "AE-2627-901"
        assert parent_pick.supplier_tax_invoice_number == "AE-2627-901"
    finally:
        stt_router.get_dispatch = orig_get_dispatch
