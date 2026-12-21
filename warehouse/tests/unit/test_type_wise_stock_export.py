import io
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.modules.reports.template_excel_exporter import export_exact_type_wise_stock
from app.modules.rings.calc import box_star_qty


def test_type_wise_stock_excludes_extra_columns_and_red_fills():
    items = [
        {
            "product_code": "IM6004",
            "challan_number": "DC1626261",
            "challan_date": "2026-12-06",
            "lr_number": "1234",
            "lr_date": "2026-12-06",
            "transporter_name": "SP Roadlines",
            "received_date": "2026-12-06",
            "total_boxes": 10,
            "box_qty_text": "10*200",
            "pallet_count": 12,
            "qty_per_pallet": 1000,
            "quantity_on_hand": 14000,
            "rate": 7.27,
            "heat_number": "5226929",
            "remarks": "",
            "vendor_name": "AASHITA ENTERPRISES",
            "warehouse_name": "SLN BLR",
            "location_name": "SLN Main",
            "quantity_available": 14000,
            "quantity_reserved": 0,
        },
        {
            "product_code": "IM6005",
            "challan_number": "DC26270787",
            "challan_date": "2026-12-05",
            "transporter_name": "SPRoadlines",
            "received_date": "2026-12-05",
            "pallet_count": 2,
            "qty_per_pallet": Decimal("10000"),
            "pallet_qty_text": box_star_qty(0, Decimal("0"), 2, Decimal("10000")),
            "quantity_on_hand": 20000,
            "rate": 8.16,
            "heat_number": "260102678",
        },
    ]

    content, _ = export_exact_type_wise_stock(items)
    wb = openpyxl.load_workbook(io.BytesIO(content))
    ws = wb["Type Wise Stock"]

    headers = [ws.cell(4, c).value for c in range(2, ws.max_column + 1)]
    forbidden = {"SUPPLIER", "WAREHOUSE", "LOCATION", "AVAILABLE QTY", "RESERVED QTY"}
    assert forbidden.isdisjoint(set(headers))
    assert ws.max_column == 19
    assert ws.auto_filter.ref == "B4:S6"

    # Conditional formatting removed so Basic Value (O) and Heat No (P) stay white.
    assert len(ws.conditional_formatting) == 0
    for row in (5, 6):
        assert ws.cell(row, 15).fill.fill_type is None
        assert ws.cell(row, 16).fill.fill_type is None

    # Pallets formatted as <count>*<qty_per_pallet> like BOX * QTY.
    assert ws.cell(5, 10).value == "10*200"
    assert ws.cell(5, 11).value == 12
    assert ws.cell(5, 12).value == "12*1000"
    assert ws.cell(5, 12).number_format == "@"
    assert ws.cell(6, 11).value == 2
    assert ws.cell(6, 12).value == "2*10000"
