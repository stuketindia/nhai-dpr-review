"""Trace every BOQ quantity in the cost-estimate abstracts back to its measurement sheet.

The workbook is formula-linked: Abs!B6 = 'Mes'!I14 (a measurement total, itself =SUM(lines)), and the abstract's
item number/description point at the item's header row in the measurement sheet ('Mes'!A8). We read the workbook
twice (formulas and cached values) and record, per item:
  - where the quantity comes from (or that it was typed in),
  - whether that measurement total belongs to the same item (it lies between the item's header and the next one),
  - whether quantity = referenced total, and whether the total = the sum of its lines.
Rules then flag typed-in quantities, quantities taken from another item, and sums that don't add up."""
from __future__ import annotations

import re

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

from ..inventory import FileInfo
from ..models import Fact, Method, Source
from .excel_cost import _is_int_like, is_column_number_row
from .excel_util import get_sheet, sheets_starting

EXTRACTOR_VER = "excel-measure-0.1"
REF = re.compile(r"^=\+?'?([^'!]+?)'?!\$?([A-Z]{1,3})\$?(\d+)$")
ANY_REF = re.compile(r"'?([^'!=+(]+?)'?!\$?([A-Z]{1,3})\$?(\d+)")
SUM_RANGE = re.compile(r"^=\+?SUM\(\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)\)$", re.I)


def _src(fi, ws_title, cell, snippet="") -> Source:
    col = column_index_from_string(re.match(r"[A-Z]+", cell).group(0))
    return Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, sheet=ws_title, cell=cell,
                  row=int(re.search(r"\d+", cell).group(0)), col=col, text_snippet=str(snippet)[:200])


def _fact(fi, key, field, raw, norm, src, method=Method.excel_cell, inputs=None, unit=None) -> Fact:
    return Fact(record_type="qty_trace", record_key=key, field=field, value_raw=str(raw), value_norm=norm, unit=unit,
                sources=[src], method=method, inputs=inputs or [], extractor_ver=EXTRACTOR_VER)


def _raw(v) -> str:
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    return str(v).strip() if v is not None else ""


MAX_SUM_SPAN = 5000  # rows; workbooks are untrusted input


def sum_lines(ws, col: str, a: int, b: int) -> float | None:
    """Sum of the numeric cells col[a..b]; None when the range is implausible (never iterate a huge range)."""
    if not (1 <= a <= b) or b - a > MAX_SUM_SPAN or b > (ws.max_row or 0) + 1:
        return None
    c = column_index_from_string(col)
    vals = [row[0] for row in ws.iter_rows(min_row=a, max_row=b, min_col=c, max_col=c, values_only=True)]
    return float(sum(v for v in vals if isinstance(v, (int, float))))


def _header_row(fws, row: int, cols: dict) -> tuple[str, int] | None:
    """The measurement sheet + row the abstract's item number / description point at."""
    for c in (cols.get("sr", 1), cols.get("description")):
        if not c:
            continue
        v = fws.cell(row, c).value
        m = REF.match(v) if isinstance(v, str) else None
        if m:
            return m.group(1).strip(), int(m.group(3))
    return None


def parse_qty_traces(fi: FileInfo) -> list[Fact]:
    wbf = openpyxl.load_workbook(fi.path, data_only=False)
    wbv = openpyxl.load_workbook(fi.path, data_only=True)
    out: list[Fact] = []
    for fws in sheets_starting(wbf, "abs"):
        vws = wbv[fws.title]
        # header row and columns (same logic as the abstract parser)
        hdr = next((r for r in range(1, 26) if str(vws.cell(r, 1).value or "").strip().lower().startswith("sr")), None)
        if hdr is None:
            continue
        cols = {"sr": 1}
        for c in range(1, 13):
            h = str(vws.cell(hdr, c).value or "").strip().lower()
            for kw, name in (("quantity", "qty"), ("description", "description")):
                if h.startswith(kw) and name not in cols:
                    cols[name] = c
        if "qty" not in cols:
            continue
        items = [r for r in range(hdr + 1, min(vws.max_row, 2000) + 1) if _is_int_like(vws.cell(r, 1).value)
                 and not is_column_number_row([v for v in (vws.cell(r, c).value for c in range(1, 13))
                                               if v not in (None, "")])]
        heads = {r: _header_row(fws, r, cols) for r in items}
        # item header rows per measurement sheet, in SHEET order (the abstract may list items in another order)
        sheet_heads: dict[str, list[int]] = {}
        for h in heads.values():
            if h:
                sheet_heads.setdefault(h[0].strip().lower(), []).append(h[1])
        seen: dict[str, int] = {}
        for i, r in enumerate(items):
            base = f"cost:{fws.title}#{int(float(vws.cell(r, 1).value))}"
            seen[base] = seen.get(base, 0) + 1
            key = base if seen[base] == 1 else f"{base}~{seen[base]}"
            qcell = f"{get_column_letter(cols['qty'])}{r}"
            qf, qv = fws[qcell].value, vws[qcell].value
            if qf is None and qv is None:
                continue  # no quantity at all on this line: the abstract parser already shows it as missing
            qsrc = _src(fi, fws.title, qcell, qf)
            out.append(_fact(fi, key, "qty", _raw(qv), qv if isinstance(qv, (int, float)) else None, qsrc))
            is_formula = isinstance(qf, str) and qf.startswith("=")
            out.append(_fact(fi, key, "qty_formula", qf if is_formula else _raw(qf), qf if is_formula else None, qsrc,
                             method=Method.excel_formula))
            out.append(_fact(fi, key, "typed_in", _raw(qf), 0 if is_formula else 1, qsrc, method=Method.derived,
                             inputs=[f"{key}|qty_formula"]))
            if not is_formula:
                continue
            m = REF.match(qf) or ANY_REF.search(qf)
            if not m:
                continue
            ref_sheet, ref_col, ref_row = m.group(1).strip(), m.group(2), int(m.group(3))
            ref_cell = f"{ref_col}{ref_row}"
            try:
                rws_v, rws_f = get_sheet(wbv, ref_sheet), get_sheet(wbf, ref_sheet)
            except KeyError:
                continue
            out.append(_fact(fi, key, "ref_sheet", ref_sheet, rws_v.title, qsrc, method=Method.derived,
                             inputs=[f"{key}|qty_formula"]))
            out.append(_fact(fi, key, "ref_cell", ref_cell, ref_cell, qsrc, method=Method.derived,
                             inputs=[f"{key}|qty_formula"]))
            rv = rws_v[ref_cell].value
            rsrc = _src(fi, rws_v.title, ref_cell, rws_f[ref_cell].value)
            out.append(_fact(fi, key, "ref_value", _raw(rv), rv if isinstance(rv, (int, float)) else None, rsrc))
            if isinstance(qv, (int, float)) and isinstance(rv, (int, float)):
                out.append(_fact(fi, key, "qty_diff", f"{_raw(qv)} vs {_raw(rv)}", round(abs(qv - rv), 6), qsrc,
                                 method=Method.derived, inputs=[f"{key}|qty", f"{key}|ref_value"]))
            # does the referenced total sit inside this item's block of the measurement sheet?
            head = heads.get(r)
            if head and head[0].strip().lower() == rws_v.title.strip().lower():
                start = head[1]
                later = [h for h in sheet_heads.get(head[0].strip().lower(), []) if h > start]
                end = min(later) if later else None
                inside = int(ref_row >= start and (end is None or ref_row < end))
                out.append(_fact(fi, key, "item_header_row", str(start), start, rsrc, method=Method.derived,
                                 inputs=[f"{key}|ref_value"]))
                out.append(_fact(fi, key, "in_item_block", f"row {ref_row} in [{start}, {end or 'end'})", inside, rsrc,
                                 method=Method.derived, inputs=[f"{key}|ref_value"]))
            # is the total the sum of its lines?
            tf = rws_f[ref_cell].value
            sm = SUM_RANGE.match(tf) if isinstance(tf, str) else None
            if sm and sm.group(1) == sm.group(3) and isinstance(rv, (int, float)):
                col, a, b = sm.group(1), int(sm.group(2)), int(sm.group(4))
                total = sum_lines(rws_v, col, a, b)
                if total is None:
                    continue
                out.append(_fact(fi, key, "lines_sum", f"SUM({col}{a}:{col}{b})", round(total, 6), rsrc,
                                 method=Method.derived, inputs=[f"{key}|ref_value"]))
                out.append(_fact(fi, key, "sum_diff", f"{_raw(total)} vs {_raw(rv)}", round(abs(total - rv), 6), rsrc,
                                 method=Method.derived, inputs=[f"{key}|ref_value"]))
    return out
