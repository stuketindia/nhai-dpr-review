"""Cost Estimate workbook -> tcs_segment (TCS Schedule sheet), boq_item (abstract sheets), cost_summary (RECAP).

Abstract sheets don't share a column layout (some have no 'Reference' column), so columns are found
by header text. Empty cells produce no fact: an absent quantity is not a zero quantity."""
from __future__ import annotations

import logging

from ..inventory import FileInfo
from ..models import ChainageSystem, Fact
from ..normalize import parse_chainage, parse_quantity
from .. import names
from .excel_util import XCell, cell_fact, grid, open_wb, sheets_starting

log = logging.getLogger(__name__)

# header keyword (lowercase, startswith) -> field ; first match per field wins (left to right)
ABS_HEADERS = [("quantity", "qty"), ("unit", "unit"), ("reference", "morth_ref"),
               ("description", "description"), ("rate", "rate"), ("amount", "amount")]
NUMERIC = {"qty", "rate", "amount"}


def _is_int_like(v) -> bool:
    try:
        return float(str(v).strip()) == int(float(str(v).strip()))
    except (TypeError, ValueError):
        return False


def is_column_number_row(values) -> bool:
    """'1 2 3 4 5 7 8' under a table header: small whole numbers rising from 1."""
    ints = [int(float(v)) for v in values] if values and all(_is_int_like(v) for v in values) else []
    return len(ints) >= 4 and ints[0] == 1 and ints[-1] <= 20 and all(b > a for a, b in zip(ints, ints[1:]))


def _num(cell: XCell):
    v, _ = parse_quantity(cell.value)
    return int(v) if v is not None and float(v).is_integer() and abs(v) < 1e15 else v


def _tcs_sheet(fi: FileInfo, wb) -> list[Fact]:
    try:
        ws = names.find_sheet(wb, "sheet.tcs_schedule")
    except KeyError:
        return []  # named differently in this DPR: nothing read (the recovery agent may find it)
    cols = {"B": ("from_km", "ch"), "C": ("to_km", "ch"), "D": ("length_m", "n"), "E": ("tcs_code", "t"),
            "F": ("lane_config", "t"), "G": ("terrain", "t")}
    out = []
    for cells in grid(ws, min_row=7):
        sr = cells[0]
        if not sr.empty and str(sr.value).strip().lower().startswith("sr") and out:
            break  # a second table (summary) starts below the schedule
        if sr.empty or not _is_int_like(sr.value):
            continue
        key = f"cost:TCS#{int(float(sr.value))}"
        for c in cells[1:7]:
            if c.empty:
                continue
            field, kind = cols[c.coordinate.rstrip("0123456789")]
            if kind == "ch":
                norm, unit, system = parse_chainage(c.value), "km", ChainageSystem.design
            elif kind == "n":
                norm, unit, system = _num(c), "m", None
            else:
                norm, unit, system = str(c.value).strip(), None, None
            out.append(cell_fact(fi, ws, c, record_type="tcs_segment", record_key=key, field=field,
                                 value_norm=norm, unit=unit, header="TCS Schedule", chainage_system=system))
    return out


def _abstract(fi: FileInfo, ws) -> list[Fact]:
    rows = list(grid(ws, min_row=1, max_col=12))
    header_idx = next((i for i, r in enumerate(rows[:25])
                       if not r[0].empty and str(r[0].value).strip().lower().startswith("sr")), None)
    if header_idx is None:
        log.warning("abstract sheet %r: no 'Sr. No.' header found, skipped", ws.title)
        return []
    colmap: dict[int, str] = {}
    for c in rows[header_idx]:
        if c.empty:
            continue
        h = str(c.value).strip().lower()
        for kw, field in ABS_HEADERS:
            if h.startswith(kw) and field not in colmap.values():
                colmap[c.col] = field
                break
    desc_col = next((col for col, f in colmap.items() if f == "description"), None)
    out: list[Fact] = []
    last_key = None
    seen: dict[str, int] = {}
    for r in rows[header_idx + 1:]:
        sr = r[0]
        if is_column_number_row([c.value for c in r if not c.empty]):
            continue  # the column-number row under the header ('1 2 3 4 5 7 8'), not an item
        if not sr.empty and _is_int_like(sr.value):
            base = f"cost:{ws.title}#{int(float(sr.value))}"
            seen[base] = seen.get(base, 0) + 1
            last_key = base if seen[base] == 1 else f"{base}~{seen[base]}"  # Sr. No. restarts in some sheets
            for c in r:
                field = colmap.get(c.col)
                if field is None or c.empty:
                    continue
                norm = _num(c) if field in NUMERIC else str(c.value).strip()
                out.append(cell_fact(fi, ws, c, record_type="boq_item", record_key=last_key, field=field,
                                     value_norm=norm, header=field))
        elif sr.empty and last_key and desc_col:
            d = r[desc_col - 1]
            if not d.empty and str(d.value).strip().lower().startswith("item no"):
                out.append(cell_fact(fi, ws, d, record_type="boq_item", record_key=last_key, field="item_ref",
                                     value_norm=str(d.value).strip(), header="item_ref"))
    return out


def _recap(fi: FileInfo, ws) -> list[Fact]:
    out = []
    for r in grid(ws, min_row=1, max_col=6):
        a, b, c = r[0], r[1], r[2]
        if not a.empty and _is_int_like(a.value) and not b.empty:
            key = f"cost:{ws.title}#{int(float(a.value))}"
        elif not b.empty and str(b.value).strip().lower().startswith("total civil cost:"):
            key = f"cost:{ws.title}#total_civil"
        else:
            continue
        out.append(cell_fact(fi, ws, b, record_type="cost_summary", record_key=key, field="label",
                             value_norm=str(b.value).strip()))
        if not c.empty:
            out.append(cell_fact(fi, ws, c, record_type="cost_summary", record_key=key, field="amount_inr",
                                 value_norm=_num(c), unit="INR"))
    return out


def parse_cost_estimate(fi: FileInfo) -> list[Fact]:
    wb = open_wb(fi)
    try:
        facts = _tcs_sheet(fi, wb)
        for ws in sheets_starting(wb, "abs"):
            facts += _abstract(fi, ws)
        for ws in sheets_starting(wb, "recap"):
            facts += _recap(fi, ws)
        return facts
    finally:
        wb.close()
