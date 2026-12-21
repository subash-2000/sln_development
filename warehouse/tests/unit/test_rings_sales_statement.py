import sys
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.modules.rings.service import RingsService


class _ScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


@pytest.mark.asyncio
async def test_sales_statement_prefers_invoice_rate_else_master_rate_and_computes_values():
    company_id = uuid.uuid4()
    vendor_id = uuid.uuid4()
    customer_id = uuid.uuid4()
    prod_invoiced = uuid.uuid4()
    prod_master = uuid.uuid4()
    doc_uploaded_id = uuid.uuid4()
    doc_pending_id = uuid.uuid4()

    doc_uploaded = SimpleNamespace(
        id=doc_uploaded_id,
        document_number="OUT-001",
        workflow="JOB_WORK",
        vendor_id=vendor_id,
        vendor=SimpleNamespace(name="AASHITA ENTERPRISES"),
        customer_id=customer_id,
        customer=SimpleNamespace(name="SKF India Limited"),
        parent_document_id=None,
        supplier_document_number="DC-1",
        supplier_document_date=date(2026, 12, 1),
        transporter_name="SP Roadlines",
        sln_challan_number="SLN-1",
        sln_challan_date=date(2026, 12, 5),
        supplier_customer_invoice_number=None,
        supplier_tax_invoice_number="INV-1",
        supplier_customer_invoice_date=None,
        po_number="PO-1",
        packing_weight=Decimal("10.000"),
        gross_weight=Decimal("100.000"),
        pending_invoice_remark=None,
        created_at=datetime(2026, 12, 5, 10, 0),
        lines=[
            SimpleNamespace(
                id=uuid.uuid4(),
                product_id=prod_invoiced,
                vendor_id=vendor_id,
                product=SimpleNamespace(sku="OM6305"),
                heat_number="H1",
                pallet_count=1,
                box_count=0,
                quantity=Decimal("1000"),
                unit_rate=Decimal("0"),
                per_ring_weight=Decimal("0.050000"),
                source_document_number="DC-1",
                source_document_date=date(2026, 12, 1),
            ),
            SimpleNamespace(
                id=uuid.uuid4(),
                product_id=prod_master,
                vendor_id=vendor_id,
                product=SimpleNamespace(sku="IM6004"),
                heat_number="H2",
                pallet_count=2,
                box_count=0,
                quantity=Decimal("2000"),
                unit_rate=Decimal("0"),
                per_ring_weight=Decimal("0.040000"),
                source_document_number="DC-2",
                source_document_date=date(2026, 12, 1),
            ),
        ],
    )

    doc_pending = SimpleNamespace(
        id=doc_pending_id,
        document_number="OUT-002",
        workflow="JOB_WORK",
        vendor_id=vendor_id,
        vendor=SimpleNamespace(name="AASHITA ENTERPRISES"),
        customer_id=customer_id,
        customer=SimpleNamespace(name="SKF India Limited"),
        parent_document_id=None,
        supplier_document_number="DC-3",
        supplier_document_date=date(2026, 12, 2),
        transporter_name="SP Roadlines",
        sln_challan_number="SLN-2",
        sln_challan_date=date(2026, 12, 6),
        supplier_customer_invoice_number=None,
        supplier_tax_invoice_number=None,
        supplier_customer_invoice_date=None,
        po_number="PO-2",
        packing_weight=Decimal("5.000"),
        gross_weight=Decimal("50.000"),
        pending_invoice_remark=None,
        created_at=datetime(2026, 12, 6, 10, 0),
        lines=[
            SimpleNamespace(
                id=uuid.uuid4(),
                product_id=prod_invoiced,
                vendor_id=vendor_id,
                product=SimpleNamespace(sku="OM6305"),
                heat_number="H3",
                pallet_count=1,
                box_count=0,
                quantity=Decimal("500"),
                unit_rate=Decimal("0"),
                per_ring_weight=Decimal("0.050000"),
                source_document_number="DC-3",
                source_document_date=date(2026, 12, 2),
            ),
        ],
    )

    tracking = SimpleNamespace(
        id=uuid.uuid4(),
        delivery_challan_id=doc_uploaded_id,
        invoice_number="AE-2627-597",
        invoice_date=date(2026, 12, 5),
        invoice_amount=Decimal("999999.00"),
        tax_amount=Decimal("5000.00"),
        product_prices={
            str(prod_invoiced): {"unit_rate": "12.50", "basic_value": "12500.00"},
        },
        remarks=None,
        packing_weight=None,
        gross_weight=None,
        eway_bill_number=None,
        ackn_copies_status=None,
    )

    master_rates = [
        SimpleNamespace(vendor_id=vendor_id, product_id=prod_invoiced, unit_rate=Decimal("10.0000")),
        SimpleNamespace(vendor_id=vendor_id, product_id=prod_master, unit_rate=Decimal("7.2700")),
    ]

    db = AsyncMock()
    db.scalars = AsyncMock(side_effect=[_ScalarResult([tracking]), _ScalarResult(master_rates)])

    service = RingsService(db)
    service.repo = AsyncMock()
    service.repo.list_documents = AsyncMock(return_value=([doc_uploaded, doc_pending], 2))
    service._supplier_challan_references = AsyncMock(
        return_value={
            line.id: (line.source_document_number, line.source_document_date)
            for doc in (doc_uploaded, doc_pending)
            for line in doc.lines
        }
    )

    rows = await service.sales_statement(company_id)
    assert len(rows) == 3

    # Row 0: invoice uploaded with product price -> uses invoice rate 12.50, basic = 12500.00, inv = 12500 + 5000
    assert rows[0].unit_rate == Decimal("12.50")
    assert rows[0].basic_value == Decimal("12500.00")
    assert rows[0].igst_amount == Decimal("5000.00")
    assert rows[0].invoice_value == Decimal("17500.00")

    # Row 1: invoice uploaded without price for prod_master -> falls back to product master rate 7.27
    assert rows[1].unit_rate == Decimal("7.2700")
    assert rows[1].basic_value == Decimal("14540.00")
    assert rows[1].igst_amount is None
    assert rows[1].invoice_value == Decimal("14540.00")

    # Row 2: no invoice uploaded -> uses product master rate 10.00 for prod_invoiced
    assert rows[2].unit_rate == Decimal("10.0000")
    assert rows[2].basic_value == Decimal("5000.00")
    assert rows[2].igst_amount is None
    assert rows[2].invoice_value == Decimal("5000.00")


@pytest.mark.asyncio
async def test_update_sales_line_rate_overrides_master_and_updates_tracking_price():
    company_id = uuid.uuid4()
    user_id = uuid.uuid4()
    vendor_id = uuid.uuid4()
    customer_id = uuid.uuid4()
    product_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    line_id = uuid.uuid4()

    line = SimpleNamespace(
        id=line_id,
        product_id=product_id,
        vendor_id=vendor_id,
        product=SimpleNamespace(sku="OM6305"),
        heat_number="H1",
        pallet_count=1,
        box_count=0,
        quantity=Decimal("100"),
        unit_rate=Decimal("10.0000"),
        basic_value=Decimal("1000.00"),
        is_rate_overridden=False,
        per_ring_weight=Decimal("0.050000"),
        source_document_number="DC-1",
        source_document_date=date(2026, 12, 1),
    )
    doc = SimpleNamespace(
        id=doc_id,
        document_number="ROT-001",
        document_type="OUTWARD",
        status="POSTED",
        workflow="JOB_WORK",
        vendor_id=vendor_id,
        vendor=SimpleNamespace(name="AASHITA ENTERPRISES"),
        customer_id=customer_id,
        customer=SimpleNamespace(name="SKF India Limited"),
        parent_document_id=None,
        supplier_document_number="DC-1",
        supplier_document_date=date(2026, 12, 1),
        transporter_name="SP Roadlines",
        sln_challan_number="SLN-1",
        sln_challan_date=date(2026, 12, 5),
        supplier_customer_invoice_number=None,
        supplier_tax_invoice_number="AE-1",
        supplier_customer_invoice_date=None,
        po_number="PO-1",
        packing_weight=Decimal("5.000"),
        gross_weight=Decimal("10.000"),
        pending_invoice_remark=None,
        updated_by_id=None,
        created_at=datetime(2026, 12, 5, 10, 0),
        lines=[line],
    )
    tracking = SimpleNamespace(
        id=uuid.uuid4(),
        delivery_challan_id=doc_id,
        invoice_number="AE-1",
        invoice_date=date(2026, 12, 5),
        invoice_amount=Decimal("1500.00"),
        tax_amount=Decimal("180.00"),
        product_prices={str(product_id): {"unit_rate": "10.00", "basic_value": "1000.00"}},
        remarks=None,
        packing_weight=None,
        gross_weight=None,
        eway_bill_number=None,
        ackn_copies_status=None,
        updated_by_id=None,
    )
    master_rates = [
        SimpleNamespace(vendor_id=vendor_id, product_id=product_id, unit_rate=Decimal("10.0000")),
    ]

    db = AsyncMock()
    db.add = lambda *args, **kwargs: None
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.scalar = AsyncMock(return_value=tracking)
    db.scalars = AsyncMock(side_effect=[_ScalarResult([tracking]), _ScalarResult(master_rates)])

    service = RingsService(db)
    service.repo = AsyncMock()
    service.repo.get_by_id = AsyncMock(return_value=doc)
    service.repo.list_documents = AsyncMock(return_value=([doc], 1))
    service._supplier_challan_references = AsyncMock(
        return_value={line.id: ("DC-1", date(2026, 12, 1))}
    )

    updated = await service.update_sales_line_rate(
        doc_id, line_id, Decimal("14.50"), company_id, user_id
    )

    assert line.unit_rate == Decimal("14.5000")
    assert line.basic_value == Decimal("1450.00")
    assert line.is_rate_overridden is True
    assert tracking.product_prices[str(product_id)] == {
        "unit_rate": "14.5000",
        "basic_value": "1450.00",
    }
    assert updated.line_id == line_id
    assert updated.unit_rate == Decimal("14.5000")
    assert updated.basic_value == Decimal("1450.00")
    assert updated.invoice_value == Decimal("1630.00")
