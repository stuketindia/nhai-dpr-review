"""PDF tables -> facts, for born-digital schedules.

Schedule tables have multi-row headers with merged cells, and some values (e.g. span arrangement
'1 | x | 3.0') are spread over several cells. So instead of trusting column indices we place each
data cell under the header cells sitting above its horizontal centre, build a label from them, and map
the label to a field. Cells landing on the same field in a row are joined left-to-right, and the
source box is the union of their boxes."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pymupdf

from .. import names
from ..inventory import FileInfo
from ..models import ChainageSystem, DocType, Fact, Method, Source, StructureType
from ..normalize import is_nil, map_structure_type, parse_chainage, parse_quantity, parse_spans

EXTRACTOR_VER = "pdf-tables-0.1"

# (field, chainage system or None, regex on the label lowercased with all spaces removed); first hit wins
# (field, chainage system, vocabulary key): the label patterns live in vocab_names.yaml; first match wins
LABEL_RULES: list[tuple[str, str | None, str]] = [
    ("sr", None, "col.sched.sr"),
    ("ch_km", "existing", "col.sched.ch_existing"),
    ("ch_km", "design", "col.sched.ch_design"),
    ("from_km", "design", "col.sched.from"),
    ("to_km", "design", "col.sched.to"),
    ("ch_km", "unknown", "col.sched.ch_unknown"),
    ("provision", None, "col.sched.provision"),
    ("crossing_type", None, "col.sched.crossing_type"),
    ("status", None, "col.sched.status"),
    ("footpath_lhs_m", None, "col.sched.footpath_left"),
    ("footpath_rhs_m", None, "col.sched.footpath_right"),
    ("footpath_m", None, "col.sched.footpath"),
    ("span_arrangement", None, "col.sched.span"),
    ("clearance_m", None, "col.sched.clearance"),
    ("lhs_width_m", None, "col.sched.lhs"),
    ("rhs_width_m", None, "col.sched.rhs"),
    ("skew_deg", None, "col.sched.skew"),
    ("remarks", None, "col.sched.remarks"),
    ("length_m", None, "col.sched.length"),
    ("tcs_code", None, "col.sched.tcs"),
    ("description", None, "col.sched.description"),
    ("structure_name", None, "col.sched.structure_name"),
    ("sr_width_m", None, "col.sched.width_sr"),
    ("width_m", None, "col.sched.width"),
]
TEXT_FIELDS = {"remarks", "description", "structure_name", "tcs_code", "crossing_type", "status", "provision"}
CH_FIELDS = {"ch_km", "from_km", "to_km", "ch_km_alt"}
_CH_PREFIX = re.compile(r"^(existing|design)\s*ch(ainage)?\.?\s*", re.I)
_CH_SIDE = re.compile(r"\s*\((lhs|rhs|lhs\s*/\s*rhs|both\s*sides?)\)\s*$", re.I)


def _chainage(raw: str, system: str | None) -> tuple[float | None, str | None]:
    """The cell's own words override the column: 'Existing Ch 150+250 (LHS)' is an existing chainage."""
    m = _CH_PREFIX.match(raw)
    if m:
        system = m.group(1).lower()
    core = _CH_SIDE.sub("", _CH_PREFIX.sub("", raw))
    return parse_chainage(core), system
_SR = re.compile(r"^\d+\.?$")
_HEADING = re.compile(r"^\d+(\.\d+){0,3}\.?\s+[A-Za-z(*]")


def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def map_label(label: str) -> tuple[str, str | None] | None:
    if not re.sub(r"\s+", "", label or ""):
        return None
    for fld, system, key in LABEL_RULES:
        if names.match_label(key, label):
            return (fld, system)
    return None


def map_columns(header: list[str]) -> dict[int, tuple[str, str | None]]:
    out: dict[int, tuple[str, str | None]] = {}
    used: set[str] = set()
    for i, h in enumerate(header):
        m = map_label(h)
        if m and m[0] not in used:
            out[i] = m
            used.add(m[0])
    return out


@dataclass
class TCell:
    text: str
    bbox: tuple[float, float, float, float]


@dataclass
class RawTable:
    page: int  # 1-based
    bbox: tuple[float, float, float, float]
    header: list[TCell]  # header cells with text, from all header rows, top-down
    rows: list[list[TCell]]  # data rows: only non-empty cells
    section: str = ""
    table_id: str = ""
    header_key: str = ""
    section_page: int | None = None  # where the heading line is (may be an earlier page)
    section_bbox: tuple | None = None
    caption: str = ""                # a short title line right above the table ('Minor Bridge'), if any
    caption_page: int | None = None
    caption_bbox: tuple | None = None

    def label_for(self, cell: TCell) -> str:
        cx = (cell.bbox[0] + cell.bbox[2]) / 2
        hits = [h for h in self.header if h.bbox[0] - 0.5 <= cx <= h.bbox[2] + 0.5]
        hits.sort(key=lambda h: (h.bbox[1], h.bbox[0]))
        return " ".join(h.text for h in hits)


@dataclass
class _Doc:
    fi: FileInfo
    doc: pymupdf.Document
    section: str = ""
    section_page: int | None = None
    section_bbox: tuple | None = None
    last: RawTable | None = None
    keys: dict[str, int] = field(default_factory=dict)


def _first_text(row: list) -> str:
    return next((_norm(c) for c in row if c not in (None, "") and _norm(c)), "")


def _headings(page: pymupdf.Page, table_rects: list[pymupdf.Rect]) -> list[tuple[float, str, tuple]]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            r = pymupdf.Rect(ln["bbox"])
            if any(t.contains(r) or (t & r).get_area() > 0.5 * r.get_area() for t in table_rects):
                continue
            text = _norm("".join(s["text"] for s in ln["spans"]))
            if _HEADING.match(text) and len(text) < 140:
                out.append((r.y0, text, tuple(round(v, 2) for v in r)))
    return sorted(out)


CAPTION_GAP = 40.0  # pt: a caption sits just above its table
# captions naming a cross-drainage item that is not a culvert or bridge: its rows are not counted as either
NOT_A_STRUCTURE_TYPE = re.compile(r"\b(?:canal\s+)?s[iy]phons?\b|\baqueducts?\b", re.I)


def _captions(page: pymupdf.Page, table_rects: list[pymupdf.Rect]) -> list[tuple[float, str, tuple]]:
    """Short title lines outside tables that name a structure type ('Minor Bridge', 'Major Bridge'): (bottom y, text,
    box). Numbered section headings are not captions."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            r = pymupdf.Rect(ln["bbox"])
            if any(t.contains(r) or (t & r).get_area() > 0.5 * r.get_area() for t in table_rects):
                continue
            text = _norm("".join(s["text"] for s in ln["spans"]))
            if (text and len(text) <= 40 and not _HEADING.match(text)
                    and (map_structure_type(text) != StructureType.OTHER or NOT_A_STRUCTURE_TYPE.search(text))):
                out.append((r.y1, text, tuple(round(v, 2) for v in r)))
    return out


def extract_tables(st: _Doc, page_no: int) -> list[RawTable]:
    page = st.doc[page_no - 1]
    found = page.find_tables().tables
    rects = [pymupdf.Rect(t.bbox) for t in found]
    heads = _headings(page, rects)
    caps = _captions(page, rects)
    out = []
    for n, t in enumerate(sorted(found, key=lambda t: t.bbox[1])):
        texts = t.extract()
        boxes = [r.cells for r in t.rows]
        first_data = next((i for i, r in enumerate(texts)
                           if _SR.match(_first_text(r)) or is_nil(_first_text(r)) and _first_text(r)), len(texts))
        header = [TCell(_norm(texts[i][j]), boxes[i][j]) for i in range(first_data) for j in range(len(texts[i]))
                  if boxes[i][j] is not None and _norm(texts[i][j])]
        rows = [[TCell(_norm(texts[i][j]), boxes[i][j]) for j in range(len(texts[i]))
                 if boxes[i][j] is not None and _norm(texts[i][j])] for i in range(first_data, len(texts))]
        above = [(h, b) for y, h, b in heads if y < t.bbox[1]]
        rt = RawTable(page=page_no, bbox=tuple(t.bbox), header=header, rows=[r for r in rows if r],
                      table_id=f"p{page_no}_t{n + 1}")
        rt.header_key = re.sub(r"\W+", "", " ".join(h.text for h in header).lower())
        carried = (st.section, st.section_page, st.section_bbox)
        if not header and st.last is not None:  # continuation without a repeated header (same x layout)
            rt.header, rt.header_key = st.last.header, st.last.header_key
            rt.section, rt.section_page, rt.section_bbox = st.last.section, st.last.section_page, st.last.section_bbox
        elif above:
            rt.section, rt.section_page, rt.section_bbox = above[-1][0], page_no, above[-1][1]
        elif st.last is not None and rt.header_key == st.last.header_key:  # same table continued on the next page
            rt.section, rt.section_page, rt.section_bbox = st.last.section, st.last.section_page, st.last.section_bbox
        else:
            rt.section, rt.section_page, rt.section_bbox = carried
        if rt.section:
            st.section, st.section_page, st.section_bbox = rt.section, rt.section_page, rt.section_bbox
        prev_bottom = max([pymupdf.Rect(o.bbox).y1 for o in out] + [0.0])
        cap = [c for c in caps if prev_bottom <= c[0] <= t.bbox[1] + 1 and t.bbox[1] - c[0] <= CAPTION_GAP]
        if cap:
            rt.caption, rt.caption_page, rt.caption_bbox = cap[-1][1], page_no, cap[-1][2]
        elif st.last is not None and rt.section == st.last.section and (
                not header or rt.header_key == st.last.header_key):  # the captioned table continues here
            rt.caption, rt.caption_page, rt.caption_bbox = st.last.caption, st.last.caption_page, st.last.caption_bbox
        st.last = rt
        out.append(rt)
    return out


def _union(boxes) -> tuple[float, float, float, float]:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _row_fields(t: RawTable, row: list[TCell]) -> dict[str, tuple[str, tuple, str | None]]:
    """field -> (joined raw text, union bbox, chainage system)"""
    acc: dict[str, list[TCell]] = {}
    systems: dict[str, str | None] = {}
    labels: dict[str, str] = {}
    for c in sorted(row, key=lambda c: c.bbox[0]):
        label = t.label_for(c)
        m = map_label(label)
        if not m:
            continue
        fld = m[0]
        if fld in CH_FIELDS and fld in labels and labels[fld] != label:
            fld = f"{fld}_alt"  # a second chainage column (e.g. existing vs design) is kept apart, never joined
        labels.setdefault(fld, label)
        acc.setdefault(fld, []).append(c)
        systems.setdefault(fld, m[1])
    return {f: (" ".join(c.text for c in cs), _union([c.bbox for c in cs]), systems[f]) for f, cs in acc.items()}


def _fact(st: _Doc, t: RawTable, key: str, rtype: str, fld: str, raw: str, bbox, norm, unit=None,
          system=None, method=Method.table_parse, inputs=None) -> Fact:
    return Fact(record_type=rtype, record_key=key, field=fld, value_raw=raw, value_norm=norm, unit=unit,
                sources=[Source(file_id=st.fi.file_id, file_name=st.fi.name, doc_type=st.fi.doc_type, page=t.page,
                                bbox=tuple(round(v, 2) for v in bbox), section=t.section, table_id=t.table_id,
                                text_snippet=raw[:200])],
                method=method, chainage_system=ChainageSystem(system) if system else None,
                inputs=inputs or [], extractor_ver=EXTRACTOR_VER)


def _value_facts(st, t, key, rtype, fields: dict) -> list[Fact]:
    out = []
    for fld, (raw, bbox, system) in fields.items():
        if fld == "sr" or is_nil(raw):
            continue
        if fld in CH_FIELDS:
            norm, system = _chainage(raw, system)
            out.append(_fact(st, t, key, rtype, fld, raw, bbox, norm, "km", system))
        elif fld == "span_arrangement":
            out.append(_fact(st, t, key, rtype, fld, raw, bbox, raw))
            sp = parse_spans(raw)
            m = re.fullmatch(r"(\d{1,2})\s+(\d+(?:\.\d+)?)", raw.strip())
            if sp is None and m:  # Schedule A writes pipes as 'count diameter', e.g. '2 0.9' = two 0.9 m pipes
                sp = parse_spans(f"{m.group(1)} x {m.group(2)}")
            if sp:
                ref = [f"{key}|span_arrangement"]
                out.append(_fact(st, t, key, rtype, "span_count", raw, bbox, sp["span_count"], None, None,
                                 Method.derived, ref))
                out.append(_fact(st, t, key, rtype, "total_span_m", raw, bbox, sp["total_span_m"], "m", None,
                                 Method.derived, ref))
                out.append(_fact(st, t, key, rtype, "min_span_m", raw, bbox, min(sp["spans_m"]), "m", None,
                                 Method.derived, ref))
        elif fld in TEXT_FIELDS:
            out.append(_fact(st, t, key, rtype, fld, raw, bbox, raw))
        else:
            num, unit = parse_quantity(raw)
            if num is not None and fld in ("length_m",) and float(num).is_integer():
                num = int(num)
            out.append(_fact(st, t, key, rtype, fld, raw, bbox, num, unit or ("deg" if fld == "skew_deg" else "m")))
    return out


def _unique(st: _Doc, key: str) -> str:
    st.keys[key] = st.keys.get(key, 0) + 1
    return key if st.keys[key] == 1 else f"{key}~{st.keys[key]}"


def _tables(fi: FileInfo):
    st = _Doc(fi=fi, doc=pymupdf.open(fi.path))
    try:
        for p in range(1, len(st.doc) + 1):
            for t in extract_tables(st, p):
                yield st, t
    finally:
        st.doc.close()


def parse_tcs_schedule_pdf(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    for st, t in _tables(fi):
        for row in t.rows:
            fields = _row_fields(t, row)
            sr = fields.get("sr", ("",))[0]
            if not _SR.match(sr) or "from_km" not in fields:
                continue
            key = _unique(st, f"tcs_pdf:TCS#{sr.rstrip('.')}")
            out += _value_facts(st, t, key, "tcs_segment", fields)
    return out


def parse_schedule_structures(fi: FileInfo) -> list[Fact]:
    prefix = fi.doc_type.value
    out: list[Fact] = []
    for st, t in _tables(fi):
        # a caption right above the table ('Minor Bridge') says what its rows are, before the section heading does
        caption_type = map_structure_type(t.caption) if t.caption else StructureType.OTHER
        if t.caption and NOT_A_STRUCTURE_TYPE.search(t.caption):
            continue  # e.g. 'Canal Syphon': not a culvert or a bridge, whatever the section heading says
        section_type = caption_type if caption_type != StructureType.OTHER else \
            map_structure_type(re.sub(r"^\d+(\.\d+)*\.?\s*", "", t.section))
        type_text, type_page, type_bbox = ((t.caption, t.caption_page, t.caption_bbox)
                                           if caption_type != StructureType.OTHER
                                           else (t.section, t.section_page or t.page, t.section_bbox))
        for row in t.rows:
            fields = _row_fields(t, row)
            if "ch_km" not in fields or not _SR.match(fields.get("sr", ("",))[0]):
                continue
            row_type = map_structure_type(fields["structure_name"][0]) if "structure_name" in fields else StructureType.OTHER
            stype = row_type if row_type != StructureType.OTHER else section_type
            if stype == StructureType.OTHER:
                continue
            key = _unique(st, f"{prefix}:{stype.value}@{fields['ch_km'][0]}")
            raw_type, tb, _ = fields.get("structure_name", (type_text, fields["ch_km"][1], None))
            facts = _value_facts(st, t, key, "structure", fields)
            # the type comes from the row's own column, or else from the section heading above the table
            if "structure_name" in fields:
                facts.append(_fact(st, t, key, "structure", "structure_type", fields["structure_name"][0],
                                   fields["structure_name"][1], stype.value))
            else:
                # cite the heading line itself, so the verifier checks it like any other value
                facts.append(Fact(record_type="structure", record_key=key, field="structure_type",
                                  value_raw=type_text, value_norm=stype.value,
                                  sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type,
                                                  page=type_page, bbox=type_bbox,
                                                  section=t.section, table_id=t.table_id,
                                                  text_snippet=type_text[:200])],
                                  method=Method.table_parse, reason="type_from_heading",
                                  extractor_ver=EXTRACTOR_VER))
            out += facts
    return out


# ---------- listed sections: tables of chainage ranges (Schedule D deviations, Schedule B deficiencies) ----------
_SPEED = re.compile(r"^(\d{2,3})\s*(?:km/?h|kmph)$", re.I)


def _range_kind(page_text: str, section: str, description: str, header: str = "") -> str:
    h = header.lower()
    if "land use" in h:
        return "land_use"
    if re.search(r"\btrees?\b|plantation", h):
        return "plantation"
    if re.search(r"\bkv\b|crossing", h):
        return "utility"
    if "carriageway" in h and "existing" in h:
        return "existing_lanes"
    if "location" in h and "existing" in h:
        return "built_up_location"
    if re.search(r"deviation\s+in\s+design\s*speed", page_text, re.I):
        return "speed_deviation"
    if re.search(r"sharp\s+curve", description, re.I):
        return "deficiency"
    if re.search(r"realign", section, re.I):
        return "realignment"
    return "other"


def parse_range_tables(fi: FileInfo) -> list[Fact]:
    """Rows holding a FROM and a TO chainage become `listed_section` records (sections another document lists)."""
    out: list[Fact] = []
    page_text: dict[int, str] = {}
    land_use: list[tuple[str, float, float, TCell, Fact, _Doc, RawTable]] = []
    for st, t in _tables(fi):
        if t.page not in page_text:
            page_text[t.page] = st.doc[t.page - 1].get_text()
        header_text = " ".join(h.text for h in t.header)
        for n, row in enumerate(t.rows, start=1):
            cells = sorted(row, key=lambda c: c.bbox[0])
            if not cells or not _SR.match(cells[0].text):
                continue
            chs, speed, length, desc = [], None, None, []
            length_label = ""
            for c in cells[1:]:
                label = t.label_for(c)
                m = map_label(label)
                # the chainage system comes only from words in the header (or cell), never from 'From'/'To' alone
                low = label.lower()
                hdr_system = "existing" if "existing" in low else "design" if "design" in low else None
                norm, system = _chainage(c.text, hdr_system)
                if norm is not None and "+" in c.text:
                    chs.append((c, norm, system or "unknown"))
                elif _SPEED.match(c.text):
                    speed = c
                elif m and m[0] == "length_m":
                    if length is None:  # the first length column; others (e.g. LT next to 11 KV) are not mixed in
                        length, length_label = c, label
                elif parse_quantity(c.text)[0] is None:
                    desc.append(c)
            pair = None
            for sys_pref in ("design", "unknown", "existing"):
                same = [x for x in chs if x[2] == sys_pref]
                if len(same) >= 2:
                    pair = same[:2]
                    break
            if pair is None:
                continue
            key = _unique(st, f"{fi.doc_type.value}:SEC#{t.page}.{n}")
            description = " ".join(c.text for c in desc)
            kind = _range_kind(page_text[t.page], t.section, description, header_text)
            (a, a_km, a_sys), (b, b_km, _) = pair
            out.append(_fact(st, t, key, "listed_section", "from_km", a.text, a.bbox, a_km, "km", a_sys))
            out.append(_fact(st, t, key, "listed_section", "to_km", b.text, b.bbox, b_km, "km", a_sys))
            if speed is not None:
                out.append(_fact(st, t, key, "listed_section", "speed_kmph", speed.text, speed.bbox,
                                 int(_SPEED.match(speed.text).group(1)), "km/h"))
            if length is not None:
                num, unit = parse_quantity(length.text)
                if num is not None and re.search(r"\bkm\b", length_label, re.I):
                    num = round(num * 1000, 3)  # the column is in km; stored in m (raw text kept as printed)
                out.append(_fact(st, t, key, "listed_section", "length_m", length.text, length.bbox, num, "m"))
                if num is not None:
                    span = round(abs(b_km - a_km) * 1000, 3)
                    out.append(_fact(st, t, key, "listed_section", "length_diff_m", length.text, length.bbox,
                                     round(abs(num - span), 3), "m", method=Method.derived,
                                     inputs=[f"{key}|from_km", f"{key}|to_km", f"{key}|length_m"]))
            if desc:
                # each part cites its own cell (joined), so scattered cells are verified one by one
                out.append(Fact(record_type="listed_section", record_key=key, field="description",
                                value_raw=" | ".join(c.text for c in desc), value_norm=description,
                                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type,
                                                page=t.page, bbox=tuple(round(v, 2) for v in c.bbox),
                                                section=t.section, table_id=t.table_id, text_snippet=c.text)
                                         for c in desc],
                                method=Method.joined, extractor_ver=EXTRACTOR_VER))
            if kind == "land_use" and desc:
                out.append(_fact(st, t, key, "listed_section", "land_use", desc[0].text, desc[0].bbox,
                                 desc[0].text.strip().lower()))
                land_use.append((key, a_km, b_km, b, None, st, t))
            # the kind is our classification of the table, cited to the row's first chainage cell
            out.append(Fact(record_type="listed_section", record_key=key, field="kind", value_raw=a.text,
                            value_norm=kind, sources=[Source(file_id=fi.file_id, file_name=fi.name,
                                                             doc_type=fi.doc_type, page=t.page, bbox=a.bbox,
                                                             section=t.section, table_id=t.table_id,
                                                             text_snippet=f"classified as {kind}")],
                            method=Method.table_parse, extractor_ver=EXTRACTOR_VER))
    # land-use stretches must join end to end: gap (or overlap) to the next stretch, in metres
    land_use.sort(key=lambda x: x[1])
    for (key, _, to_km, to_cell, _, st, t), nxt in zip(land_use, land_use[1:]):
        gap = round((nxt[1] - to_km) * 1000, 3)
        out.append(_fact(st, t, key, "listed_section", "gap_to_next_m", to_cell.text, to_cell.bbox, gap, "m",
                         method=Method.derived, inputs=[f"{key}|to_km", f"{nxt[0]}|from_km"]))
    return out


# ---------- Schedule D: the list of deviations from the Manual ----------
def parse_deviation_list(fi: FileInfo) -> list[Fact]:
    """Rows of tables headed 'Clause No. | Details of Item | Description of Deviation' -> `deviation` records."""
    out: list[Fact] = []
    for st, t in _tables(fi):
        hdr = " ".join(h.text for h in t.header).lower()
        if "clause" not in hdr or "deviation" not in hdr:
            continue
        for row in t.rows:
            cells = sorted(row, key=lambda c: c.bbox[0])
            if not cells or not _SR.match(cells[0].text):
                continue
            by: dict[str, list[TCell]] = {}
            for c in cells[1:]:
                lab = t.label_for(c).lower()
                fld = "clause" if "clause" in lab else "item" if "item" in lab else "description" if "deviation" in lab \
                    else None
                if fld:
                    by.setdefault(fld, []).append(c)
            sr = cells[0].text.rstrip(".")
            key = _unique(st, f"{fi.doc_type.value}:DEV#{sr}")
            out.append(_fact(st, t, key, "deviation", "sr", cells[0].text, cells[0].bbox, int(sr)))
            for fld, cs in by.items():
                raw = " ".join(c.text for c in cs)
                out.append(_fact(st, t, key, "deviation", fld, raw, _union([c.bbox for c in cs]), raw))
    return out


# ---------- printed totals in any table ----------
# ---------------- located facilities (Schedule C: truck lay-byes, bus shelters, ...) ----------------
# the kind comes from the heading just above the table; patterns are tried on that text, the latest match wins
FACILITY_KINDS = [(r"truck\s*lay[\s-]*b(y|ye|yes)\b|truck\s*lay[\s-]*bys?", "truck_layby"),
                  (r"bus\s*(bays?|shelters?|stops?)", "bus_shelter"),
                  (r"rest\s*areas?|wayside\s*amenit", "rest_area")]


def _facility_heading(st: _Doc, t: RawTable) -> tuple[str, str, tuple, int] | None:
    """(kind, matched heading text, its bbox, its page) from the 160 pt of text just above the table."""
    page = st.doc[t.page - 1]
    clip = pymupdf.Rect(0, max(0, t.bbox[1] - 160), page.rect.width, t.bbox[1])
    text = " ".join(page.get_text("text", clip=clip).split())
    best = None
    for pat, kind in FACILITY_KINDS:
        for m in re.finditer(pat, text, re.I):
            if best is None or m.start() > best[0]:
                best = (m.start(), kind, m.group(0))
    if not best:
        return None
    hits = page.search_for(best[2], clip=clip)
    if not hits:
        return None
    r = hits[-1]
    return best[1], best[2], (r.x0, r.y0, r.x1, r.y1), t.page


def parse_facilities(fi: FileInfo) -> list[Fact]:
    """Rows of a table that has a Side column and one chainage column, under a facility heading, become
    `facility` records: kind, ch_km, side, nos. The chainage system is taken only from the column header."""
    out: list[Fact] = []
    last: tuple[str, int, tuple] | None = None  # (header_key, page, heading) of the previous facility table
    for st, t in _tables(fi):
        labels = [h.text.lower() for h in t.header]
        if not any(re.fullmatch(r"side", x.strip()) for x in labels):
            continue
        if any(re.search(r"\bto\b", x) for x in labels):
            continue  # a from-to table is a listed section, not a point facility
        head = _facility_heading(st, t)
        if not head and last and last[0] == t.header_key and t.page == last[1] + 1:
            head = last[2]  # the same table continued on the next page under a repeated header
        if not head:
            continue
        last = (t.header_key, t.page, head)
        kind, head_text, head_bbox, head_page = head
        for row in t.rows:
            cells = {}
            for c in row:
                lab = t.label_for(c).lower()
                if re.fullmatch(r"side", lab.strip()):
                    cells["side"] = c
                elif re.search(r"chainage|^from|location", lab) and parse_chainage(c.text) is not None:
                    cells.setdefault("ch_km", (c, lab))
                elif re.match(r"nos?\.?$|number", lab.strip()):
                    cells["nos"] = c
                elif _SR.match(c.text) and "sr" in lab.replace(" ", ""):
                    cells["sr"] = c
            if "ch_km" not in cells:
                continue
            c, lab = cells["ch_km"]
            system = "design" if "design" in lab else "existing" if "existing" in lab else None
            sr = cells["sr"].text.rstrip(".") if "sr" in cells else c.text
            key = _unique(st, f"{fi.doc_type.value}:FAC#{kind}.{sr}")
            out.append(_fact(st, t, key, "facility", "ch_km", c.text, c.bbox, parse_chainage(c.text), "km", system))
            kf = _fact(st, t, key, "facility", "kind", head_text, head_bbox, kind, method=Method.regex)
            kf.sources[0].text_snippet = head_text
            kf.sources[0].page = head_page
            out.append(kf)
            if "side" in cells:
                out.append(_fact(st, t, key, "facility", "side", cells["side"].text, cells["side"].bbox,
                                 cells["side"].text.upper()))
            if "nos" in cells:
                n, _ = parse_quantity(cells["nos"].text)
                if n is not None:
                    out.append(_fact(st, t, key, "facility", "nos", cells["nos"].text, cells["nos"].bbox, n))
    return out


# ---------------- junction lists (Schedule B §3, Main Report junction improvement) ----------------
JUNCTION_CATS = [(r"grade[\s-]*separat\w*", "grade_separated"), (r"major\s+(?:junction|intersection)s?\b", "major"),
                 (r"minor\s+(?:junction|intersection)s?\b", "minor")]  # whole words, so the cited text checks


def _junction_category(st: _Doc, t: RawTable) -> tuple[str, str, tuple, int] | None:
    """(category, heading text, its bbox, page) from the nearest keyword above the table, or at the bottom of
    the previous page when the table starts a page."""
    for pg, clip in ((t.page, None), (t.page - 1, "bottom")):
        if pg < 1:
            continue
        page = st.doc[pg - 1]
        if clip is None:
            rect = pymupdf.Rect(0, max(0, t.bbox[1] - 200), page.rect.width, t.bbox[1])
        else:
            rect = pymupdf.Rect(0, page.rect.height * 0.6, page.rect.width, page.rect.height)
        text = " ".join(page.get_text("text", clip=rect).split())
        best = None
        for pat, cat in JUNCTION_CATS:
            for m in re.finditer(pat, text, re.I):
                if best is None or m.start() > best[0]:
                    best = (m.start(), cat, m.group(0))
        if best:
            hits = page.search_for(best[2], clip=rect)
            if hits:
                r = hits[-1]
                return best[1], best[2], (r.x0, r.y0, r.x1, r.y1), pg
    return None


def _jtype(text: str) -> str | None:
    t = text.strip().upper()
    if t.startswith("CROSS") or t.startswith("X") or t.startswith("+"):
        return "X"
    if t[:1] in ("T", "Y"):
        return t[:1]
    return None


def parse_junctions(fi: FileInfo) -> list[Fact]:
    """Rows of junction tables (header has a junction/type column, 'Leads to' and a design chainage) become
    `junction` records: ch_km, jtype (X / T / Y), leads_to, category (major / minor / grade_separated)."""
    out: list[Fact] = []
    last = None  # (header_key, page, category tuple) of the previous junction table
    for st, t in _tables(fi):
        head = " ".join(h.text for h in t.header).lower()
        if "leads" not in head or "chainage" not in head or not re.search(r"\btype\b", head):
            continue
        cat = _junction_category(st, t)
        if (cat is None or (last and last[0] == t.header_key and t.page == last[1] + 1
                            and not any(r and r[0].text.rstrip(".") == "1" for r in t.rows[:1]))) and last \
                and last[0] == t.header_key and t.page in (last[1], last[1] + 1):
            cat = last[2]  # the same table continued (serial numbers go on)
        if cat is None:
            continue
        last = (t.header_key, t.page, cat)
        category, head_text, head_bbox, head_page = cat
        for row in t.rows:
            cells = {}
            for c in sorted(row, key=lambda c: c.bbox[0]):
                lab = t.label_for(c).lower()
                if "chainage" in lab and parse_chainage(c.text) is not None:
                    cells.setdefault("ch", (c, lab))
                elif re.search(r"\btype\b", lab) and _jtype(c.text):
                    cells.setdefault("type", c)
                elif "leads" in lab and c.text.strip() not in ("-", "–"):
                    cells.setdefault("leads", []).append(c)
                elif _SR.match(c.text) and lab.replace(" ", "").startswith("sr"):
                    cells.setdefault("sr", c)
            if "ch" not in cells or ("type" not in cells and "sr" not in cells):
                continue  # a numbered row with a chainage is a junction even when its type cell is blank
            c, lab = cells["ch"]
            system = "design" if "design" in lab else "existing" if "existing" in lab else None
            key = _unique(st, f"{fi.doc_type.value}:JN#{category}.{c.text}")
            out.append(_fact(st, t, key, "junction", "ch_km", c.text, c.bbox, parse_chainage(c.text), "km", system))
            tc = cells.get("type")
            if tc is not None:
                out.append(_fact(st, t, key, "junction", "jtype", tc.text, tc.bbox, _jtype(tc.text)))
                out.append(_fact(st, t, key, "junction", "type_stated", tc.text, tc.bbox, 1))
            else:  # checklist F1: the type of every junction identified
                out.append(_fact(st, t, key, "junction", "type_stated", c.text, c.bbox, 0))
            if cells.get("leads"):
                ls = cells["leads"]
                out.append(_fact(st, t, key, "junction", "leads_to", ls[0].text, ls[0].bbox,
                                 " / ".join(x.text for x in ls)))
            kf = _fact(st, t, key, "junction", "category", head_text, head_bbox, category, method=Method.regex)
            kf.sources[0].page, kf.sources[0].text_snippet = head_page, head_text
            out.append(kf)
    return out


def parse_junction_counts(fi: FileInfo) -> list[Fact]:
    """'Major Junctions (Nos.) 05 03' in a summary table: the proposed (last) count against the number of
    junctions of that category the same document lists."""
    rows = {}
    for f in parse_junctions(fi):
        if f.field == "category":
            rows.setdefault(f.value_norm, []).append(f.record_key)
    out: list[Fact] = []
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            text = " ".join(page.get_text().split())
            for m in re.finditer(r"(Major|Minor)\s+Junctions\s*\(Nos\.?\)\s*((?:\d+|-)\s+)?(\d+)\b", text, re.I):
                cat = m.group(1).lower()
                key = f"{fi.doc_type.value}:JNCOUNT#{cat}"
                if any(f.record_key == key for f in out):
                    continue
                hits = page.search_for(m.group(3), clip=page.search_for(m.group(1) + " Junctions")[0] + (0, -5, 400, 5)) \
                    if page.search_for(m.group(1) + " Junctions") else []
                if not hits:
                    continue
                stated = int(m.group(3))
                listed = len(rows.get(cat, []))
                src = Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                             bbox=tuple(round(v, 2) for v in hits[-1]), text_snippet=m.group(0))
                mk = lambda fld, raw, norm, method=Method.regex, inputs=None: Fact(
                    record_type="junction_count", record_key=key, field=fld, value_raw=str(raw), value_norm=norm,
                    sources=[src], method=method, inputs=inputs or [], extractor_ver=EXTRACTOR_VER)
                out.append(mk("category", m.group(3), cat))
                out.append(mk("stated", m.group(3), stated))
                refs = [f"{k}|category" for k in rows.get(cat, [])]
                out.append(mk("listed", f"{listed} {cat} junctions listed in the document's tables", listed,
                              Method.derived, refs or [f"{key}|stated"]))
                out.append(mk("diff", f"{stated} stated vs {listed} listed", abs(stated - listed), Method.derived,
                              [f"{key}|stated", f"{key}|listed"]))
                gs = len(rows.get("grade_separated", []))
                out.append(mk("grade_separated_listed", f"{gs} junctions below grade separators listed", gs,
                              Method.derived, [f"{k}|category" for k in rows.get("grade_separated", [])] or [f"{key}|stated"]))
    finally:
        doc.close()
    return out


def _is_total_row(row: list[TCell]) -> bool:
    """'Total', 'Total:', 'Sub-total', 'Grand Total' as the row's first text cell."""
    return bool(row) and bool(re.match(r"^(sub[\s-]*|grand\s+)?total\b", row[0].text.strip().lower()))


def parse_table_totals(fi: FileInfo) -> list[Fact]:
    """A row starting with 'Total' -> its printed numbers, the sum of the same column's numbers in that table
    (including the table's continuation on earlier pages), and the difference. The computed sum cites every cell it
    adds up (method 'joined'), so it is checked like any other value."""
    out: list[Fact] = []
    group: list[tuple[RawTable, list[TCell]]] = []  # rows of the current table, across continuation pages
    prev: RawTable | None = None
    for st, t in _tables(fi):
        rows_sorted = [sorted(r, key=lambda c: c.bbox[0]) for r in t.rows]
        first_sr = next((int(r[0].text.rstrip(".")) for r in rows_sorted if r and _SR.match(r[0].text)), None)
        last_sr = next((int(r[0].text.rstrip(".")) for _, r in reversed(group) if r and _SR.match(r[0].text)), None)
        ended = any(r and r[0].text.lower().startswith("total") for _, r in group[-1:])
        same_header = prev is not None and t.header_key == prev.header_key
        serial_goes_on = first_sr is not None and last_sr is not None and first_sr == last_sr + 1
        continues = prev is not None and t.page in (prev.page, prev.page + 1) and not ended \
            and (same_header or (serial_goes_on and t.page == prev.page + 1))
        if not continues:
            group = []
        rows = [sorted(r, key=lambda c: c.bbox[0]) for r in t.rows]
        start = len(group)
        group.extend((t, r) for r in rows)
        prev = t
        for ri, row in enumerate(rows):
            if not row or not row[0].text.lower().startswith("total"):
                continue
            # a Total adds up the rows since the previous total row of the same table (sub-totals per group)
            here = start + ri
            since = max((i for i in range(here) if group[i][1] and _is_total_row(group[i][1])), default=-1) + 1
            for c in row[1:]:
                printed, _ = parse_quantity(c.text)
                if printed is None:
                    continue
                label = t.label_for(c)
                cx = (c.bbox[0] + c.bbox[2]) / 2
                members = []
                for gt, other in group[since:here]:
                    if not other or _is_total_row(other):
                        continue
                    for oc in other:
                        if gt.label_for(oc) == label and abs((oc.bbox[0] + oc.bbox[2]) / 2 - cx) < 25:
                            v, _ = parse_quantity(oc.text)
                            if v is not None:
                                members.append((gt, oc, v))
                if len(members) < 2:
                    continue
                key = _unique(st, f"{fi.doc_type.value}:TOTAL#{t.table_id}.{len(out)}")
                total = round(sum(v for _, _, v in members), 6)
                f_total = _fact(st, t, key, "table_total", "printed_total", c.text, c.bbox, printed)
                f_total.sources[0].section = f"{t.section} | column: {label}".strip(" |")
                out.append(f_total)
                out.append(Fact(record_type="table_total", record_key=key, field="computed_sum",
                                value_raw=" | ".join(oc.text for _, oc, _ in members), value_norm=total,
                                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type,
                                                page=gt.page, bbox=tuple(round(x, 2) for x in oc.bbox),
                                                section=gt.section, table_id=gt.table_id, text_snippet=oc.text)
                                         for gt, oc, _ in members],
                                method=Method.joined, extractor_ver=EXTRACTOR_VER))
                out.append(_fact(st, t, key, "table_total", "diff", c.text, c.bbox, round(abs(printed - total), 6),
                                 method=Method.derived, inputs=[f"{key}|printed_total", f"{key}|computed_sum"]))
    return out
