"""Additional supplier inward layouts. Legacy supplier parsers remain separate."""

import re
from dataclasses import replace

from .inward_document_parser import (
    InwardDocumentParseResult, ParsedLineItem, _apply_item_logistics,
    _finish_result, _parse_flexible_date, _to_number,
)

SUPPLIERS = (
    ("AGRASEN", "AGRASEN ENGINEERING INDUSTRIES PRIVATE LIMITED", r"AGRASENENGINEERING"),
    ("DEEPESH", "DEEPESH ENGINEERING WORKS", r"DEEPESHENGINEER[IL]NGWORKS"),
    ("FALSAN", "FALSAN INDUSTRIAL SOLUTION & SERVICES LLP", r"FALSANINDUSTRIAL"),
    ("PERFECT", "PERFECT TURNERS", r"PERFECTTURNERS"),
    ("PUSHP", "PUSHP ENTERPRISES", r"PUSHPENTERPRISES"),
    ("TURNING_POINT", "TURNING POINT", r"TURNINGPOINT"),
    ("DELTAS", "DELTAS TRADE LINK", r"DELTASTRADELINK"),
)
DATE = r"\d{1,2}[-/.](?:\d{1,2}|[A-Za-z]{3,9})[-/.]\d{2,4}"
NUMBER = r"[\d,]+(?:\.\d+)?"
UOM = r"Nos?\.?|Pcs?\.?|Kgs?\.?|UNT|EA"
HSN = r"\d{2}\.?\d{2}\.?\d{4}"
REF = r"[\w/-]*\d[\w/-]*"


def _first(pattern, text):
    match = re.search(pattern, text, re.I | re.M)
    return match.group(1).strip() if match else None


def _sku(description):
    ring_code = re.search(r"\b(?:IM|OM)[ -]*\d{4}(?=\dRS|HSL|3M)", description, re.I)
    if ring_code:
        return re.sub(r"[ -]", "", ring_code.group()).upper()
    code = re.search(r"\b(?:IM|OM)[ -]*BB[ -]*\d[\w-]*(?:[ -]\d{4}[A-Z][\w-]*)?|\b(?:IM|OM)[ -]*\d{4}(?:-\d{3})?", description, re.I)
    if code:
        return re.sub(r"[ -]", "", code.group()).upper()
    ring = re.search(r"\b(INNER|OUTER)\s+RING\s+(\d{3,5})", description, re.I)
    if ring:
        return ("IM" if ring[1].upper() == "INNER" else "OM") + ring[2]
    return description


def _packing(item, text, pallet_supplier):
    counts = {"box": [], "pallet": []}
    for match in re.finditer(r"(\d+)\s*(BOX(?:ES)?|PALLETS?)\s*[X*]\s*([\d,]+)", text, re.I):
        counts["box" if match[2].upper().startswith("BOX") else "pallet"].append((int(match[1]), _to_number(match[3])))
    if pallet_supplier and not counts["pallet"]:
        pair = re.search(r"(?m)^\s*(\d+)\s*[X*]\s*([\d,]+)\s*$", text, re.I)
        if pair and int(pair[1]) * _to_number(pair[2]) == item.quantity:
            counts["pallet"].append((int(pair[1]), _to_number(pair[2])))
    heat = _first(r"\bHEAT\s*(?:NO\.?|NUMBER)?\s*[:：.-]?\s*([A-Z0-9/-]*\d[A-Z0-9/-]*(?:[ \t]+[A-Z](?=[ \t]*$))?)", text)
    item.lot_number = re.sub(r"\s+", "", heat) if heat else None
    for kind, groups in counts.items():
        if len(groups) > 1 and len({qty for _, qty in groups}) > 1 and sum(count * qty for count, qty in groups) == item.quantity:
            return [
                replace(item, quantity=count * qty, packing_detail=f"{count} {kind} x {qty:g}",
                        **{f"{kind}_count": count, f"qty_per_{kind}": qty})
                for count, qty in groups
            ]
    for kind, groups in counts.items():
        if groups and len({qty for _, qty in groups}) == 1:
            setattr(item, f"{kind}_count", sum(count for count, _ in groups))
            setattr(item, f"qty_per_{kind}", groups[0][1])
    detail = [f"{count} {kind} x {qty:g}" for kind, groups in counts.items() for count, qty in groups]
    item.packing_detail = " + ".join(detail) or None
    return [item]


def _items(page, supplier):
    patterns = (
        rf"^\s*\d*[\]'. |]*(?P<desc>(?:IM|OM)[^\n]+)\n\s*(?P<hsn>{HSN})\s*\n[ \t]*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})[ \t]*\n[ \t]*(?P<rate>{NUMBER})(?:[ \t]*(?:{UOM})|[ \t]*\n[ \t]*(?:{UOM}))[ \t]*\n(?:[^\n]*BOX[^\n]*\n)?[ \t]*{NUMBER}[ \t]*$",
        rf"^\s*\d*[' |.]*(?P<desc>(?:IM|OM)[^\n]+)\n\s*(?P<hsn>{HSN})\s*\n[ \t]*\d+(?:\.\d+)?[ \t]*%[ \t]*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})[ \t]*\n[ \t]*(?P<rate>{NUMBER})[ \t:/|]*(?:{UOM})[ \tI]*\n[ \t]*{NUMBER}[ \t]*$",
        rf"^\s*(?P<hsn>{HSN})\s*\n\s*\d+(?:\.\d+)?\s*%\s*\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n\s*(?P<rate>{NUMBER})\s*\n\s*(?:{UOM})\s*\n\s*{NUMBER}\s*\n\s*(?P<desc>(?:IM|OM)[^\n]+)",
        # Scanned challans where OCR reads the amount columns before item details.
        rf"^\s*(?P<rate>{NUMBER})\s*\|?\s*(?:{UOM})\s*\n\s*{NUMBER}\s*\n(?:(?:[^\n]*HEAT[^\n]*|No\.)\n)?\s*(?P<hsn>{HSN})\s*\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n\s*\d+[ |.]*(?P<desc>(?:IM|OM)[^\n]+)",
        rf"^\s*\d*[ |.]*(?P<desc>(?:IM|OM)[^\n]+)\n\s*(?P<hsn>{HSN})\s*\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n\s*(?P<rate>{NUMBER})\s*(?:{UOM})\s*\n\s*{NUMBER}\b",
        rf"^\s*(?P<desc>(?:IM|OM)[^\n]+)\n\s*(?P<hsn>{HSN})\s*\n[ \t]*\d+(?:\.\d+)?\s*%[ \t]*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})[ \t]*\n[ \t]*(?P<amount>{NUMBER})[ \t]*$",
        rf"^\s*(?P<desc>(?:IM|OM)[^\n]+)\n\s*(?P<hsn>{HSN})\s*\n\s*\d+(?:\.\d+)?\s*%\s*\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n\s*(?P<rate>{NUMBER})\s*(?:(?:{UOM})\s*)?\n",
        rf"^\s*(?P<desc>(?:IM|OM)[^\n]+)\n\s*(?P<hsn>{HSN})\s*\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n\s*(?P<rate>{NUMBER}|[oO])\s*\n\s*(?P<amount>{NUMBER})\b",
        # Tally invoice columns appear in reverse order in the PDF text layer.
        rf"^\s*\d+[ .]+(?P<desc>[^\n]+)\n\s*{NUMBER}\n\s*(?:{UOM})\s*\n\s*(?P<rate>{NUMBER})\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n(?:\s*\d+(?:\.\d+)?\s*%\s*\n)?\s*(?P<hsn>{HSN})\b",
        # Sequential item code, description and numeric cells.
        rf"^\s*\d+[.) ]*\n\s*(?P<desc>[^\n]+(?:\n[^\n]+)?)\n\s*(?P<hsn>{HSN})\s*\n\s*(?P<qty>{NUMBER})\s*(?P<uom>{UOM})\s*\n\s*(?P<rate>{NUMBER})\s*\n\s*{NUMBER}\b",
        # Agrasen invoice text layer emits the amount, rate and quantity first.
        rf"^\s*\d+[.) ]*\n\s*(?P<desc>[^\n]+(?:\n[^\n]+)?)\n\s*{NUMBER}\s*\n\s*(?P<rate>{NUMBER})\s*\n\s*(?P<qty>{NUMBER})\s*\n(?:\s*\d+\s*[x*]\s*[\d,]+\s*\n)?\s*(?P<hsn>{HSN})\s*\n\s*(?P<uom>{UOM})",
    )
    matches = []
    for pattern in patterns:
        for candidate in re.finditer(pattern, page, re.I | re.M):
            if not any(candidate.start() < match.end() and match.start() < candidate.end() for match in matches):
                matches.append(candidate)
    matches.sort(key=lambda match: match.start())
    items = []
    for index, match in enumerate(matches):
        description = " ".join(match["desc"].split())
        quantity = _to_number(match["qty"])
        if not quantity or not re.search(r"[A-Za-z]", description):
            continue
        rate = _to_number(match.groupdict().get("rate"))
        amount = _to_number(match.groupdict().get("amount"))
        if rate is None and amount is not None:
            rate = round(amount / quantity, 6)
        item = ParsedLineItem(description, quantity, sku_guess=_sku(description),
                              hsn=match["hsn"].replace(".", ""), rate=rate, uom=match["uom"])
        end = matches[index + 1].start() if index + 1 < len(matches) else len(page)
        detail = page[match.start():end]
        if match.groupdict().get("rate") and match.start("rate") < match.start("desc"):
            detail = page[match.start("desc"):end]
        if "." in match["qty"] and re.fullmatch(r"\d+\.\d{3}", match["qty"]) and item.uom.lower().startswith(("no", "pc")):
            packed = sum(int(count) * _to_number(each) for count, each in re.findall(r"(\d+)\s*BOX(?:ES)?\s*[x*]\s*([\d,]+)", detail, re.I))
            if packed == quantity * 1000:
                item.quantity = packed
        items.extend(_packing(item, detail, supplier in {"AGRASEN", "FALSAN"}))
    return items


def parse_additional_supplier(text, filename, pages):
    compact = re.sub(r"[^A-Z]", "", text.upper())
    supplier = next((entry for entry in SUPPLIERS if entry[2] in compact), None)
    if not supplier:
        supplier = next((entry for entry in SUPPLIERS if re.match(entry[0].replace("_", r"\s+") + r"\b", filename, re.I)), None)
    if not supplier:
        return None
    key, name, _ = supplier
    result = InwardDocumentParseResult("DELIVERY_CHALLAN", key, name, raw_ocr_text=text)
    result.supplier_gstin = _first(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9])\b", text)
    seen_pages = set()
    for page_number, page in enumerate(pages or [text], start=1):
        if re.search(r"(?im)^\s*(?:e-way bill|eway bill)\s*$", page) and not re.search(r"(?im)^\s*(?:tax )?invoice\s*$", page):
            continue
        invoice = _first(rf"^\s*Invoice\s*No\.?\s*[:：]?\s*(?:e-Way Bill No\.?\s*)?(?:Invoice\s*Date\s*[:：]?\s*)?({REF})\s*$", page)
        if not invoice and key == "DEEPESH":
            invoice = _first(r"^\s*(\d{2}-\d{2}/\d+)\s*$", page)
        if not invoice and key == "AGRASEN":
            invoice = _first(rf"^\s*(\d{{7}})\s*\n\s*{DATE}\s*$", page)
        challan = _first(rf"(?:Delivery\s*Challan|Del\.?\s*Ch\.?|^Challan)\s*No\.?\s*[:：]?\s*({REF})", page)
        if not challan:
            challan = _first(rf"^\s*((?:JW|DC)[\w/-]*\d[\w/-]*)\s*\n\s*{DATE}\b", page) or _first(r"^\s*(\d{2}-\d{2}/DC/\d+)\s*$", page)
        reference = challan or invoice
        date_text = _first(rf"(?:Del\.?\s*Ch\.?|Delivery\s*Challan|Invoice)\s*Date\s*[:：]?\s*({DATE})", page)
        if not date_text:
            date_text = _first(rf"^\s*Dated\s*[:：]?\s*({DATE})", page)
        if not date_text and invoice:
            date_text = _first(rf"\b{re.escape(invoice)}\s*\n\s*(?:\d{{12}}[|\s]*)?({DATE})\b", page)
        if not date_text and challan:
            date_text = _first(rf"\b{re.escape(challan)}\s*\n\s*(?:\d{{12}}[|\s]*)?({DATE})\b", page)
        document_date = _parse_flexible_date(date_text) if date_text else None
        page_items = _items(page, key)
        if not page_items:
            if re.search(r"(?i)description\s*of\s*goods|\bHSN\s*code\b", page) and (reference or re.search(r"(?i)quantity", page)):
                result.warnings.append(f"Page {page_number}: item rows could not be read reliably.")
            continue
        if not reference or not document_date:
            result.warnings.append(f"Page {page_number}: verify the document number and date.")
        signature = (reference, tuple((i.sku_guess, i.quantity, i.lot_number) for i in page_items))
        if reference and signature in seen_pages:
            continue
        seen_pages.add(signature)
        result.reference_document_number = result.reference_document_number or reference
        result.transaction_date = result.transaction_date or document_date
        if invoice and not challan and not result.invoice_number:
            result.invoice_number = invoice
            result.document_type = "TAX_INVOICE"
            result.reference_document_type = "PURCHASE_ORDER"
        result.po_number = result.po_number or _first(r"Buyer.s Order No\.?\s*[:：]?\s*(P\d+)", page)
        for item in page_items:
            _apply_item_logistics(item, page)
            item.challan_number = reference or item.challan_number
            item.challan_date = document_date or item.challan_date
            result.vehicle_number = result.vehicle_number or item.vehicle_number
            result.transporter_name = result.transporter_name or item.transporter_name
            result.lr_number = result.lr_number or item.lr_number
            result.lr_date = result.lr_date or item.lr_date
        result.items.extend(page_items)
    if not result.items:
        result.warnings.append(f"{name}: no reliable item rows found. Review the PDF and enter the lines manually.")
    if result.items and not result.reference_document_number:
        result.warnings.append(f"{name}: document number could not be read. Enter it before saving.")
    return _finish_result(result, text)
