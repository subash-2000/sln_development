import sys
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.pagination import PaginationParams
from app.modules.reports.repository import ReportingRepository
from app.modules.reports.schemas import InventoryReportFilter
from app.modules.reports.service import ReportingService


def test_resolve_period_dates_prefers_explicit_dates_and_computes_periods():
    explicit = InventoryReportFilter(
        date_from=date(2026, 12, 5),
        date_to=date(2026, 12, 8),
        period="MONTHLY",
    )
    assert ReportingRepository.resolve_period_dates(explicit) == (
        date(2026, 12, 5),
        date(2026, 12, 8),
    )

    single = InventoryReportFilter(
        date_from=date(2026, 12, 6),
        date_to=date(2026, 12, 6),
    )
    assert ReportingRepository.resolve_period_dates(single) == (
        date(2026, 12, 6),
        date(2026, 12, 6),
    )

    class _FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 23, 10, 0, tzinfo=tz or ZoneInfo("Asia/Kolkata"))

    with patch("app.modules.reports.repository.datetime", _FakeDateTime):
        assert ReportingRepository.resolve_period_dates(
            InventoryReportFilter(period="DAILY")
        ) == (date(2026, 12, 23), date(2026, 12, 23))
        assert ReportingRepository.resolve_period_dates(
            InventoryReportFilter(period="WEEKLY")
        ) == (date(2026, 12, 21), date(2026, 12, 23))
        assert ReportingRepository.resolve_period_dates(
            InventoryReportFilter(period="MONTHLY")
        ) == (date(2026, 12, 1), date(2026, 12, 23))
        assert ReportingRepository.resolve_period_dates(
            InventoryReportFilter(period="YEARLY")
        ) == (date(2026, 1, 1), date(2026, 12, 23))


@pytest.mark.asyncio
async def test_current_stock_report_uses_as_of_balance_and_period_movements():
    company_id = uuid.uuid4()
    product_id = uuid.uuid4()
    quant = SimpleNamespace(
        id=uuid.uuid4(),
        product_id=product_id,
        product=SimpleNamespace(
            sku="IM6004",
            name="Ring 6004",
            net_weight=Decimal("0.050"),
            category=SimpleNamespace(name="Rings"),
            uom=SimpleNamespace(code="PCS"),
        ),
        warehouse=SimpleNamespace(name="SLN BLR"),
        location=SimpleNamespace(code="MAIN"),
        vendor=SimpleNamespace(name="Aashita"),
        batch_number="H1",
        quantity_on_hand=Decimal("500"),
        quantity_reserved=Decimal("50"),
        quantity_available=Decimal("450"),
        _as_of_on_hand=Decimal("300"),
    )

    service = ReportingService(AsyncMock())
    service.repo = AsyncMock()
    service.repo.resolve_period_dates = ReportingRepository.resolve_period_dates
    service.repo.get_current_stock_report = AsyncMock(return_value=[quant])
    service.repo.count_current_stock_report = AsyncMock(return_value=1)
    service.repo.get_rings_stock_movement_totals = AsyncMock(
        return_value={(product_id, "H1"): {"received_qty": Decimal("400"), "dispatched_qty": Decimal("100")}}
    )

    with patch("app.modules.reports.service.InventoryRepository") as mock_inv_repo:
        mock_inv_repo.return_value.get_quant_challan_numbers = AsyncMock(
            return_value={quant.id: "DC-1"}
        )
        rows, total = await service.get_current_stock_report(
            company_id=company_id,
            filters=InventoryReportFilter(
                date_from=date(2026, 12, 5),
                date_to=date(2026, 12, 8),
            ),
            pagination=PaginationParams(page=1, page_size=50),
        )

    assert total == 1
    assert len(rows) == 1
    assert rows[0].quantity_on_hand == Decimal("300")
    assert rows[0].quantity_reserved == Decimal("0")
    assert rows[0].quantity_available == Decimal("300")
    assert rows[0].received_qty == Decimal("400")
    assert rows[0].dispatched_qty == Decimal("100")
    service.repo.get_rings_stock_movement_totals.assert_awaited_once_with(
        company_id,
        date_from=date(2026, 12, 5),
        date_to=date(2026, 12, 8),
    )
