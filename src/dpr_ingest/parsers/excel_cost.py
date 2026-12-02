"""Cost Estimate workbook -> tcs_segment (TCS Schedule sheet), boq_item (abstract sheets), cost_summary (RECAP),
cost_list_item (every row of a structure or junction list, with its sheet) and
feature_count (structures of each kind per list sheet). Spec: docs/superpowers/specs/2026-12-02-full-coverage-design.md

Abstract sheets don't share a column layout (some have no 'Reference' column), so columns are found
by header text. Empty cells produce no fact: an absent quantity is not a zero quantity."""
from __future__ import annotations

import logging
import re

from ..inventory import FileInfo
from ..models import ChainageSystem, Fact, Method, Source, StructureType
from ..normalize import map_structure_type, parse_chainage, parse_quantity
from .. import names
from .excel_util import EXTRACTOR_VER, XCell, cell_fact, grid, open_wb, sheets_starting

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
    return out + _spec_refs(out)


def _spec_refs(facts: list[Fact]) -> list[Fact]:
    """spec_ref_stated per BOQ line (checklist S3, V7): 1 when the line names the specification clause it is measured
    under (a Reference column, or an 'Item No.' line below it), else 0. Cited to the line's description."""
    lines: dict[str, dict[str, Fact]] = {}
    for f in facts:
        lines.setdefault(f.record_key, {})[f.field] = f
    out = []
    for key, r in lines.items():
        d = r.get("description")
        if d is None:
            continue
        ref = r.get("morth_ref") or r.get("item_ref")
        stated = 1 if ref is not None and str(ref.value_norm).strip() not in ("", "#REF!", "#N/A") else 0
        f = d.model_copy(update={"field": "spec_ref_stated", "value_norm": stated})
        out.append(f)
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


class _Cell:
    """A workbook cell in the form the shared cost-line builder takes (.text, .src)."""
    __slots__ = ("text", "src")

    def __init__(self, fi: FileInfo, ws, c: XCell):
        self.text = _raw(c.value)
        self.src = Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, sheet=ws.title,
                          cell=c.coordinate, row=c.row, col=c.col, text_snippet=str(c.value)[:200])


def _raw(v) -> str:
    """The cell's value as verify compares it (same rule as cell_fact)."""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    return str(v).strip()


def _amount(c: XCell) -> float | None:
    return float(c.value) if isinstance(c.value, (int, float)) and not isinstance(c.value, bool) else None


SR_NO = re.compile(r"^\s*s[lr]\.?\s*no\b", re.I)
CHAINAGE = re.compile(r"chainage", re.I)
TYPE_HDR = re.compile(r"\btype\b|^\s*structure\s*$|^\s*junction", re.I)
NOT_TYPE = re.compile(r"span|width|existing\s+structure", re.I)


def _list_columns(texts: dict[int, str]) -> tuple[int, list[int]] | None:
    """The chainage column (design chainage first) and the type columns (the proposed type first; a row whose
    proposed type is blank falls back to the next)."""
    chs = [c for c, t in texts.items() if CHAINAGE.search(t)]
    ch = next((c for c in chs if re.search(r"design", texts[c], re.I)), None) or next(
        (c for c in chs if not re.search(r"existing|reverse", texts[c], re.I)), None)
    types = [c for c, t in texts.items() if TYPE_HDR.search(t) and not NOT_TYPE.search(t) and c != ch]
    types.sort(key=lambda c: not re.search(r"proposed", texts[c], re.I))
    return (ch, types) if ch and types else None


def _list_sheets(fi: FileInfo, wb) -> list[Fact]:
    """Every row of a structure or junction list (a header with a serial number, a chainage and a type column), as
    cost_list_item records keyed by sheet and row, so chainages from outside the project show up; and, per sheet,
    the number of structures of each kind (repeats of one kind within 50 m merged)."""
    from .counts import STRUCTURE_KIND, MERGE_KM, _count_fact
    from .summary import _fact
    out: list[Fact] = []
    for ws in wb.worksheets:
        if ws.title.strip().lower().startswith(("abs", "mes", "recap")):
            continue
        cols = None
        members: dict[str, list[tuple[float, dict]]] = {}
        for r in grid(ws, min_row=1, max_col=30):
            texts = {c.col: str(c.value) for c in r if isinstance(c.value, str) and c.value.strip()}
            if any(SR_NO.search(t) for t in texts.values()) and any(CHAINAGE.search(t) for t in texts.values()):
                cols = _list_columns(texts)
                continue
            if cols is None:
                continue
            chc = r[cols[0] - 1]
            tyc = next((r[c - 1] for c in cols[1] if not r[c - 1].empty and isinstance(r[c - 1].value, str)), None)
            km = parse_chainage(chc.value)
            if km is None or tyc is None:
                continue
            key = f"{fi.doc_type.value}:LIST#{ws.title}#{chc.row}"
            t, c = _Cell(fi, ws, tyc), _Cell(fi, ws, chc)
            st = map_structure_type(str(tyc.value))
            rec = {"sheet": _fact("cost_list_item", key, "sheet", t.text, ws.title, t.src),
                   "item": _fact("cost_list_item", key, "item", t.text, t.text, t.src),
                   "ch_km": _fact("cost_list_item", key, "ch_km", c.text, km, c.src, unit="km")}
            rec["ch_km"].chainage_system = ChainageSystem.design
            if st != StructureType.OTHER:
                rec["structure_type"] = _fact("cost_list_item", key, "structure_type", t.text, st.value, t.src)
            out += list(rec.values())
            kind = STRUCTURE_KIND.get(st.value)
            if kind:
                members.setdefault(kind, []).append((km, rec))
        for kind, items in members.items():
            distinct: list[tuple[float, dict]] = []
            for km, rec in sorted(items, key=lambda x: x[0]):
                if not any(abs(k - km) <= MERGE_KM for k, _ in distinct):
                    distinct.append((km, rec))
            counted = _count_fact(fi.doc_type.value, kind, [rec for _, rec in distinct], "structure_type",
                                  f"structures in sheet '{ws.title}'")
            for f in counted:  # a row outside the project limits leaves the count unverified
                f.inputs = f.inputs + [f"{rec['ch_km'].record_key}|ch_km" for _, rec in distinct]
            out += counted
    return out


SUB_ESTIMATE = re.compile(r"sub\s*estimate\s*no\.?\s*([0-9]+\s*[a-z]?)\s*:\s*(.+)", re.I)
BOQ_FACILITIES = [("bus_bay", re.compile(r"\bbus\s+(?:lay[\s-]*)?bays?\b", re.I)),
                  ("truck_layby", re.compile(r"\btruck\s+lay[\s-]*by", re.I)),
                  ("toll_plaza", re.compile(r"\btoll\s+plazas?\b", re.I)),
                  ("bus_shelter", re.compile(r"\bbus\s+shelters?\b", re.I))]
NOS = re.compile(r"^\s*nos?\.?\s*$", re.I)


def _sub_estimate(text) -> tuple[str, str] | None:
    m = SUB_ESTIMATE.search(str(text)) if isinstance(text, str) else None
    return (m.group(1).replace(" ", "").lower(), " ".join(m.group(2).lower().split()).rstrip(" :")) if m else None


def _boq_facilities(fi: FileInfo, wb, facts: list[Fact]) -> list[Fact]:
    """Facilities priced by number (unit 'Nos') in an abstract sheet whose 'Sub Estimate No. N : title' heading is a
    line of the recap, as feature_count records (checklist M8). A sheet the recap does not use is not counted."""
    from .counts import _count_fact
    used = {_sub_estimate(f.value_raw) for f in facts
            if f.record_type in ("cost_summary", "cost_line") and f.field == "label"} - {None}
    priced = set()
    for ws in sheets_starting(wb, "abs"):
        for row in ws.iter_rows(min_row=1, max_row=6, max_col=8, values_only=True):
            head = next((_sub_estimate(v) for v in row if _sub_estimate(v)), None)
            if head:
                if head in used:
                    priced.add(ws.title)
                break
    lines: dict[str, dict[str, Fact]] = {}
    for f in facts:
        if f.record_type == "boq_item":
            lines.setdefault(f.record_key, {})[f.field] = f
    out: list[Fact] = []
    for key, r in lines.items():
        q, u, d = r.get("qty"), r.get("unit"), r.get("description")
        if not (q and u and d) or q.sources[0].sheet not in priced or not NOS.match(str(u.value_norm)):
            continue
        kind = next((k for k, rx in BOQ_FACILITIES if rx.search(str(d.value_norm))), None)
        if kind is None or not isinstance(q.value_norm, (int, float)) or q.value_norm <= 0:
            continue
        counted = _count_fact(fi.doc_type.value, kind, [r], "description", f"BOQ {q.sources[0].sheet}")
        for f in counted:
            if f.field == "count":
                f.value_norm, f.value_raw, f.sources, f.method = q.value_norm, q.value_raw, q.sources, q.method
                f.inputs = []
        out += counted
    return out


def tie_sheet_counts(facts: list[Fact]) -> list[Fact]:
    """A count read from a workbook sheet (a total cell, e.g. 'Major 5') that also lists rows with chainages gets a
    derived 'rows_in_project' fact over those rows' chainages: it is verified only when every row lies inside the
    project's limits. A total over another project's list then stays unverified, and match rules with verified_only
    leave it out."""
    from .summary import _fact
    rows: dict[str, list[Fact]] = {}
    sheet_of: dict[str, str] = {}
    for f in facts:
        if f.record_type == "cost_list_item" and f.field == "sheet":
            sheet_of[f.record_key] = str(f.value_norm)
    for f in facts:
        if f.record_type == "cost_list_item" and f.field == "ch_km" and f.record_key in sheet_of:
            rows.setdefault(sheet_of[f.record_key], []).append(f)
    out = []
    for f in facts:
        if f.record_type != "feature_count" or f.field != "count" or f.method == Method.derived:
            continue
        sheet = f.sources[0].sheet if f.sources else None
        listed = rows.get(sheet or "")
        if not listed:
            continue
        out.append(_fact("feature_count", f.record_key, "rows_in_project", f"{len(listed)} list rows on sheet {sheet}",
                         len(listed), f.sources[0], Method.derived, [f"{r.record_key}|ch_km" for r in listed]))
    return facts + out


def parse_cost_estimate(fi: FileInfo) -> list[Fact]:
    from .counts import tcs_covered_length
    wb = open_wb(fi)
    try:
        facts = _tcs_sheet(fi, wb)
        for ws in sheets_starting(wb, "abs"):
            facts += _abstract(fi, ws)
        for ws in sheets_starting(wb, "recap"):
            facts += _recap(fi, ws)
        facts += _list_sheets(fi, wb)
        facts += _boq_facilities(fi, wb, facts)
        return facts + tcs_covered_length(fi, facts)
    finally:
        wb.close()
