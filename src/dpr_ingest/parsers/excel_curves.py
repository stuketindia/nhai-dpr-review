"""Curve Reports workbook -> h_curve (HCR Data) and v_curve (VCR DATA) facts.

Civil 3D layout: one element per row. 'Curve' rows are simple arcs. 'Spiral-Curve-Spiral' elements
take three sub-rows numbered n.1 (spiral in), n.2 (circular arc, with Radius), n.3 (spiral out).
Column 'Length' is the element's length (arc length or spiral length), not a radius."""
from __future__ import annotations

from ..inventory import FileInfo
from ..models import ChainageSystem, Fact
from ..normalize import parse_chainage, parse_quantity
from .. import names
from .excel_util import XCell, cell_fact, open_wb, rows

DESIGN = ChainageSystem.design

# header text -> (field, kind) ; kind: ch = chainage, q = number with unit, t = text
HCR_FIELDS = {
    "Start Station": ("start_km", "ch"), "End Station": ("end_km", "ch"),
    "Radius": ("radius_m", "q"), "Minimum Radius": ("min_radius_m", "q"),
    "Minimum Radius Table": ("min_radius_ref", "t"), "Design Speed": ("design_speed_kmph", "q"),
    "Length": ("curve_length_m", "q"),
}
SPIRAL_IN = {"Start Station": ("start_km", "ch"), "Length": ("ls_in_m", "q"),
             "Minimum Spiral Length": ("min_ls_m", "q"), "Transition Length Table": ("transition_table", "t")}
SPIRAL_OUT = {"End Station": ("end_km", "ch"), "Length": ("ls_out_m", "q")}
ARC = {k: v for k, v in HCR_FIELDS.items() if k not in ("Start Station", "End Station")}
VCR_FIELDS = {
    "PVI Station": ("pvi_km", "ch"), "Profile Curve Type": ("type", "t"),
    "Profile Curve Length": ("length_m", "q"), "K Value": ("k_value", "q"),
    "Design Speed": ("design_speed_kmph", "q"), "Minimum K for Stopping Sight Distance": ("min_k_stopping", "q"),
    "Minimum K for Headlight Sight Distance": ("min_k_headlight", "q"),
    "Grade In": ("grade_in", "q"), "Grade Out": ("grade_out", "q"), "Curve Radius": ("curve_radius_m", "q"),
}


HCR_COLS = {"Type": "type", "Number": "number", "No.": "no", "Start Station": "start_station",
            "End Station": "end_station", "Radius": "radius", "Minimum Radius": "minimum_radius",
            "Minimum Radius Table": "minimum_radius_table", "Design Speed": "design_speed", "Length": "length",
            "Minimum Spiral Length": "minimum_spiral_length", "Transition Length Table": "transition_length_table"}
VCR_COLS = {"No.": "no", "PVI Station": "pvi_station", "Profile Curve Type": "profile_curve_type",
            "Profile Curve Length": "profile_curve_length", "K Value": "k_value", "Design Speed": "design_speed",
            "Minimum K for Stopping Sight Distance": "min_k_ssd",
            "Minimum K for Headlight Sight Distance": "min_k_hsd", "Grade In": "grade_in", "Grade Out": "grade_out",
            "Curve Radius": "curve_radius"}


def _canon_rows(ws, prefix: str, cols: dict[str, str]):
    """Data rows keyed by the parser's own column names, whatever this workbook calls them (names.column_header:
    built-in names, approved names, or the recovery agent's suggestion for this run)."""
    rename = None
    for rowno, row in rows(ws, header_row=1):
        if rename is None:
            rename = {}
            for canon, slug in cols.items():
                actual = names.column_header(f"{prefix}.{slug}", list(row))
                if actual is not None:
                    rename[actual] = canon
        yield rowno, {rename.get(k, k): v for k, v in row.items()}


def _row_facts(fi, ws, row: dict, fields: dict, record_type: str, key: str) -> list[Fact]:
    out = []
    for header, (field, kind) in fields.items():
        cell = row.get(header)
        if cell is None or cell.empty:
            continue
        if kind == "ch":
            norm, unit, system = parse_chainage(cell.value), "km", DESIGN
        elif kind == "q":
            norm, unit = parse_quantity(cell.value); system = None
        else:
            norm, unit, system = str(cell.value).strip(), None, None
        out.append(cell_fact(fi, ws, cell, record_type=record_type, record_key=key, field=field,
                             value_norm=norm, unit=unit, header=header, chainage_system=system))
    return out


def parse_curve_report(fi: FileInfo) -> list[Fact]:
    wb = open_wb(fi)
    facts: list[Fact] = []
    try:
        sheets = {}
        for key in ("sheet.curve_h", "sheet.curve_v"):
            try:
                sheets[key] = names.find_sheet(wb, key)
            except KeyError:
                pass  # named differently in this DPR: nothing read (the recovery agent may find it)
        ws = sheets.get("sheet.curve_h")
        for _, row in (_canon_rows(ws, "col.hcr", HCR_COLS) if ws is not None else []):
            typ = str(row["Type"].value).strip() if "Type" in row and not row["Type"].empty else ""
            number = row["Number"].value if "Number" in row else None
            if typ == "Curve":
                facts += _row_facts(fi, ws, row, HCR_FIELDS, "h_curve", f"curve_report:HC#{number}")
            elif typ == "Spiral-Curve-Spiral":
                part = round((float(row["No."].value) * 10) % 10)  # 8.1 -> 1, 8.2 -> 2, 8.3 -> 3
                fields = {1: SPIRAL_IN, 2: ARC, 3: SPIRAL_OUT}.get(part)
                if fields:
                    facts += _row_facts(fi, ws, row, fields, "h_curve", f"curve_report:HC#{number}")
        ws = sheets.get("sheet.curve_v")
        for _, row in (_canon_rows(ws, "col.vcr", VCR_COLS) if ws is not None else []):
            t = row.get("Profile Curve Type")
            if t is None or str(t.value).strip() not in ("Crest", "Sag"):
                continue
            key = f"curve_report:VC#{row['No.'].value}"
            facts += _row_facts(fi, ws, row, VCR_FIELDS, "v_curve", key)
    finally:
        wb.close()
    return facts


def parse_widening_ref(fi: FileInfo) -> list[Fact]:
    """The 'Widening' sheet's adopted extra width by radius band (columns A-B under 'Radius | Widening')."""
    wb = open_wb(fi)
    out: list[Fact] = []
    try:
        ws = names.find_sheet(wb, "sheet.widening")
    except KeyError:
        wb.close()
        return out
    try:
        for row in ws.iter_rows(min_row=2, max_row=40, max_col=2):
            a, b = row[0], row[1]
            if a.value in (None, ""):
                continue
            band = str(a.value).strip()
            if "r" not in band.lower():
                continue
            key = f"curve_report:WIDEN#{band}"
            ca, cb = XCell(a.value, a.row, a.column), XCell(b.value, b.row, b.column)
            out.append(cell_fact(fi, ws, ca, record_type="widening_ref", record_key=key, field="band", value_norm=band,
                                 header="Radius"))
            num, _ = parse_quantity(b.value)
            if num is not None:
                out.append(cell_fact(fi, ws, cb, record_type="widening_ref", record_key=key, field="adopted_m",
                                     value_norm=num, unit="m", header="Widening"))
    finally:
        wb.close()
    return out
