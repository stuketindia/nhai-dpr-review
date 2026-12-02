"""Project-level figures stated in the Main Report and the PATSC deck: land areas, project length, the spacing to the
neighbouring toll plaza, and whether each clearance is required.
Spec: docs/superpowers/specs/2026-12-01-land-length-toll-clearance-design.md

Values come from table cells (cited by cell) and from running text (cited by the box of the number nearest its
keyword in a PDF, or by slide and text box in a deck)."""
from __future__ import annotations

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass

import pymupdf

from .. import names
from ..inventory import FileInfo
from ..models import Fact, Method, Source
from ..verify import exact_hits
from .summary import Cell, _clean, _fact, _unique, table_rows

NUM = r"(\d+(?:\.\d+)?)"


# ---------------------------------------------------------------- running text

@dataclass
class Text:
    text: str          # whitespace collapsed
    group: str         # p12 (PDF page) or s12_sh3 (deck text box)
    page: int
    locate: object     # (number text, anchor text) -> Source | None


def _pdf_locator(fi: FileInfo, page: pymupdf.Page, pno: int):
    def locate(num: str, anchor: str) -> Source | None:
        hits = exact_hits(page, num)
        if not hits:
            return None
        anchors = page.search_for(anchor) if anchor else []
        if anchors:
            a = anchors[0]
            hits.sort(key=lambda h: math.hypot((h.x0 + h.x1 - a.x0 - a.x1) / 2, (h.y0 + h.y1 - a.y0 - a.y1) / 2))
        h = hits[0]
        return Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                      bbox=tuple(round(v, 2) for v in h), text_snippet=num)
    return locate


def texts(fi: FileInfo) -> Iterator[Text]:
    """PDF pages, and deck text boxes (tables are read cell by cell elsewhere)."""
    if fi.path.suffix.lower() == ".pptx":
        from pptx import Presentation
        for n, slide in enumerate(Presentation(str(fi.path)).slides, start=1):
            for k, shape in enumerate(slide.shapes, start=1):
                if not shape.has_text_frame:
                    continue
                t = _clean(shape.text_frame.text)
                if not t:
                    continue
                tid = f"s{n}_sh{k}"

                def locate(num, anchor, n=n, tid=tid, t=t):
                    return Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=n, slide=n,
                                  section=f"Slide {n}", table_id=tid, text_snippet=t[:200])
                yield Text(t, tid, n, locate)
        return
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            yield Text(" ".join(page.get_text().split()), f"p{pno}", pno, _pdf_locator(fi, page, pno))
    finally:
        doc.close()


def _cell_with(row: list[Cell], num: str) -> Cell | None:
    return next((c for c in row if re.search(rf"(?<![\d.]){re.escape(num)}(?![\d])", c.text)), None)


# ---------------------------------------------------------------- land

LAND_KINDS: list[tuple[str, str]] = [
    ("forest_reserved", "table.cost_land_reserved"),
    ("forest_protected", "table.cost_land_protected"),
    ("existing", r"existing\s+(?:land|row|right)|already\s+available|\berow\b|land\s+available"),
    ("additional", r"additional\s+(?:land|row|area)|to\s+be\s+acquired"),
    ("forest", r"forest"),
    ("private", r"private|\bpvt\b"),
    ("government", r"\bgov(?:ernment|t)\b"),
    ("total", r"total\s+(?:land|area)|land\s+required"),
]
LAND_NAMES = {"forest_reserved": "reserved forest for diversion", "forest_protected": "protected forest for diversion", "total": "total land required", "existing": "land already available (existing ROW)",
              "additional": "additional land to acquire", "private": "private land", "government": "government land",
              "forest": "forest land"}
_HA = re.compile(r"\(\s*ha\.?\s*\)|\bhectares?\b|\d\s*ha\b", re.I)
LAND_TEXT: list[tuple[str, str, str]] = [  # (kind, regex with the area as group 1, anchor words)
    ("forest_reserved", NUM + r"\s*ha\.?\s+of\s+reserved\s+forest\s+land\s+needs\s+to\s+be\s+diverted", "reserved forest"),
    ("forest_protected", NUM + r"\s*ha\.?\s+of\s+protected\s+forest\s+land\s+needs\s+to\s+be\s+diverted", "protected forest"),
    ("total", NUM + r"\s*ha\.?\s+(?:of\s+)?land\s+(?:is\s+)?required", "land required"),
    ("existing", NUM + r"\s*ha\.?\s+(?:of\s+)?land\s+is\s+already\s+available", "already available"),
    ("additional", r"additional\s+(?:row|land|area).{0,60}?(?<![\d.])" + NUM + r"\s*ha\b", "dditional"),
    ("private", NUM + r"\s*ha\.?\s+(?:is\s+)?(?:of\s+)?(?:private|pvt\.?)\s+land", "land"),
]


def land_kind(text: str) -> str | None:
    return next((k for k, rx in LAND_KINDS if (names.match(rx,text) if rx.startswith('table.')
                                             else re.search(rx, text, re.I))), None)


def _num(text: str) -> tuple[str, float] | None:
    m = re.search(r"(?<![\d.+])" + NUM + r"(?![\d+])", text.replace(",", ""))
    return (m.group(1), float(m.group(1))) if m else None


def parse_land(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    seen: dict = {}
    got: set[tuple[str, str, float]] = set()  # (group, kind, value): a table cell already read is not read again

    def add(kind: str, raw: str, value: float, src: Source, label_raw: str, label_src: Source, group: str):
        if (group, kind, value) in got:
            return
        got.add((group, kind, value))
        key = _unique(seen, f"{fi.doc_type.value}:LAND#{kind}@{group}")
        out.append(_fact("land_area", key, "kind", label_raw, kind, label_src))
        out.append(_fact("land_area", key, "name", label_raw, LAND_NAMES[kind], label_src))
        out.append(_fact("land_area", key, "area_ha", raw, value, src, unit="ha"))

    for tid, page, rows in table_rows(fi):
        header = [c for r in rows[:4] for c in r]
        total_row = next((r for r in rows if r and re.fullmatch(r"total\.?", r[0].text, re.I)), None)
        head_kinds = [(c, land_kind(c.text)) for c in sorted(header, key=lambda c: c.src.col or 0)]
        head_kinds = [(c, k) for c, k in head_kinds if k]
        if total_row and len(head_kinds) >= 2 and any(re.search(r"\(\s*ha\.?\s*\)|hectare", c.text, re.I)
                                                      for c in header):
            nums = [c for c in total_row[1:] if _num(c.text) and re.fullmatch(r"[\d.,\s]+", c.text)]
            for (hc, kind), vc in zip(reversed(head_kinds), reversed(nums)):
                raw, val = _num(vc.text)
                add(kind, raw, val, vc.src, hc.text, hc.src, tid)
            continue
        total_col = next((c.src.col for c in header if re.fullmatch(r"total", c.text, re.I)), None)
        for r in rows:
            cells = r[1:] if r and re.fullmatch(r"\d+\.?", r[0].text) else r
            if len(cells) < 2:
                continue
            lab = cells[0]
            kind = land_kind(lab.text)
            if not kind or re.search(r"status|forest\s+clearance|divert", lab.text, re.I):
                continue
            vals = [c for c in cells[1:] if c.src.col == total_col] if total_col is not None else cells[1:2]
            if not vals or not (_HA.search(lab.text) or _HA.search(vals[0].text)):
                continue
            first = _num(vals[0].text)
            if not first:
                continue
            add(kind, first[0], first[1], vals[0].src, lab.text, lab.src, tid)
            for m in re.finditer(NUM + r"\s*ha\.?\s+([a-z.]+(?:\s+[a-z]+)?)", vals[0].text[1:], re.I):
                k2 = land_kind(m.group(2))
                if k2 and k2 != kind:
                    add(k2, m.group(1), float(m.group(1)), vals[0].src, vals[0].text, vals[0].src, tid)
    for t in texts(fi):
        for kind, rx, anchor in LAND_TEXT:
            for m in re.finditer(rx, t.text, re.I):
                raw = m.group(1)
                if any((g, kind, float(raw)) in got for g, _, _ in got if g.startswith(f"p{t.page}_")):
                    continue  # the same figure already read from a table on this page
                src = t.locate(raw, anchor)
                if src is not None:
                    add(kind, raw, float(raw), src, raw, src, t.group)
    return out + land_table_sums(fi, out)


LAND_PARTS = ("existing", "forest", "government", "private")


def land_table_sums(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """A land table's parts (existing, forest, government, private land) against its printed total (checklist P2):
    land_total records with computed_ha, printed_ha and diff_ha, for tables that print a total and two or more parts.
    'Additional land' overlaps the ownership parts, so it is not added."""
    groups: dict[str, dict[str, Fact]] = {}
    for f in facts:
        if f.record_type == "land_area" and f.field == "area_ha":
            kind, group = f.record_key.split("#", 1)[1].split("@", 1)
            groups.setdefault(group.split("~")[0], {}).setdefault(kind, f)
    out: list[Fact] = []
    for group, kinds in groups.items():
        parts = [kinds[k] for k in LAND_PARTS if k in kinds]
        if "total" not in kinds or len(parts) < 2:
            continue
        total = kinds["total"]
        computed = round(sum(float(f.value_norm) for f in parts), 4)
        key = f"{fi.doc_type.value}:LANDSUM#{group}"
        srcs = [total.sources[0]] + [f.sources[0] for f in parts]
        names = " + ".join(f"{f.record_key.split('#', 1)[1].split('@')[0]} {f.value_raw}" for f in parts)
        inputs = [f"{f.record_key}|area_ha" for f in parts]
        out += [_fact("land_total", key, "computed_ha", names, computed, srcs, Method.derived, inputs, "ha"),
                _fact("land_total", key, "printed_ha", total.value_raw, total.value_norm, total.sources[0], unit="ha"),
                _fact("land_total", key, "diff_ha", f"|{computed} - {total.value_raw}|",
                      round(abs(computed - float(total.value_norm)), 4), srcs, Method.derived,
                      inputs + [f"{total.record_key}|area_ha"], "ha")]
    return out


# ---------------------------------------------------------------- project length

LENGTH_TEXT: list[tuple[str, str, str]] = [
    ("design", r"design\s+length[^.\d]{0,60}?(?<![\d.])" + NUM + r"\s*km\b", "esign Length"),
    ("design", r"road\s+length\s*[:=]?\s*" + NUM + r"\s*km\b", "Road Length"),
    ("design", r"total\s+length\s*[-–:=]\s*" + NUM + r"\s*km\b", "Total Length"),
    ("design", r"approval\s+sought[^()]{0,160}\(\s*length\s*[-–:=]\s*" + NUM + r"\s*km\s*\)", "Approval"),
    ("existing", r"existing\s+length[^.\d]{0,60}?(?<![\d.])" + NUM + r"\s*km\b", "xisting Length"),
]
LENGTH_NAMES = {"design": "design length", "existing": "existing length"}


def _rows_as_text(fi: FileInfo) -> Iterator[tuple[str, str, list[Cell]]]:
    """Deck table rows as one line of text each (PDF tables are already in the page text)."""
    if fi.path.suffix.lower() != ".pptx":
        return
    for tid, page, rows in table_rows(fi):
        for i, r in enumerate(rows):
            if r:
                yield f"{tid}_r{i}", " | ".join(c.text for c in r), r


def parse_lengths(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    seen: dict = {}
    got: set = set()

    def add(kind, raw, src, phrase, group):
        if (group, kind, raw) in got:
            return
        got.add((group, kind, raw))
        key = _unique(seen, f"{fi.doc_type.value}:LEN#{kind}@{group}")
        out.append(_fact("project_length", key, "kind", raw, kind, src, Method.regex))
        out.append(_fact("project_length", key, "name", raw, LENGTH_NAMES[kind], src, Method.regex))
        out.append(_fact("project_length", key, "length_km", raw, float(raw), src, Method.regex, unit="km"))

    for t in texts(fi):
        for kind, rx, anchor in LENGTH_TEXT:
            for m in re.finditer(rx, t.text, re.I):
                src = t.locate(m.group(1), anchor)
                if src is not None:
                    add(kind, m.group(1), src, m.group(0), t.group)
    for group, line, row in _rows_as_text(fi):
        for kind, rx, _ in LENGTH_TEXT:
            for m in re.finditer(rx, line, re.I):
                c = _cell_with(row, m.group(1))
                if c is not None:
                    add(kind, m.group(1), c.src, m.group(0), group)
    return out


# ---------------------------------------------------------------- toll plaza spacing

TOLL_STATED = [
    (NUM + r"\s*km\s+from\s+(?:the\s+)?preceding\s+toll", "preceding toll"),
    (r"distance\s+between[^.]{0,150}?toll[^.]{0,150}?(?<![\d.])" + NUM + r"\s*km\b", "distance between"),
]
TOLL_AT = re.compile(r"toll[^.]{0,120}?proposed\s+at\s+(?:design\s+)?chainage\s*(?:km\.?\s*)?(\d{1,3})\s*\+\s*(\d{3})",
                     re.I)
GAP_TOL = 0.005  # half of the 0.01 km the gaps are printed to


def parse_toll_gaps(fi: FileInfo) -> list[Fact]:
    stated: list[tuple[str, Source, str]] = []   # (raw, source, phrase)
    pair = None
    lines = [(t.text, t.locate) for t in texts(fi)]
    for group, line, row in _rows_as_text(fi):
        lines.append((line, lambda num, anchor, row=row: (_cell_with(row, num) or row[0]).src))
    for text, locate in lines:
        for rx, anchor in TOLL_STATED:
            for m in re.finditer(rx, text, re.I):
                src = locate(m.group(1), anchor)
                if src is not None:
                    stated.append((m.group(1), src, m.group(0)))
        if pair is None:
            ch = [(m, f"{m.group(1)}+{m.group(2)}") for m in TOLL_AT.finditer(text)]
            uniq = list(dict.fromkeys(c for _, c in ch))
            if len(uniq) == 2:
                srcs = [locate(c, "chainage") for c in uniq]
                if all(srcs):
                    pair = list(zip(uniq, srcs))
    out: list[Fact] = []
    seen: dict = {}
    doc = fi.doc_type.value
    ref = None  # (value, input reference)
    if pair:
        key = f"{doc}:TOLL#chainages"
        (ra, sa), (rb, sb) = pair
        a, b = (int(x) + int(y) / 1000 for x, y in (ra.split("+"), rb.split("+")))
        out.append(_fact("toll_gap", key, "toll_a_km", ra, a, sa, Method.regex, unit="km"))
        out.append(_fact("toll_gap", key, "toll_b_km", rb, b, sb, Method.regex, unit="km"))
        gap = round(abs(a - b), 3)
        out.append(_fact("toll_gap", key, "gap_km", f"|{ra} - {rb}|", gap, [sa, sb], Method.derived,
                         [f"{key}|toll_a_km", f"{key}|toll_b_km"], "km"))
        out.append(_fact("toll_gap", key, "primary", "chainages", "yes", [sa, sb], Method.derived,
                         [f"{key}|gap_km"]))
        ref = (gap, f"{key}|gap_km", f"the toll chainages {ra} and {rb} give {gap:.2f} km")
    uniq: dict[tuple, tuple] = {}
    for raw, src, phrase in stated:
        uniq.setdefault((raw, src.page, src.table_id), (raw, src, phrase))
    for i, (raw, src, phrase) in enumerate(uniq.values()):
        key = _unique(seen, f"{doc}:TOLL#stated")
        val = float(raw)
        out.append(_fact("toll_gap", key, "gap_km", raw, val, src, Method.regex, unit="km"))
        primary = "yes" if ref is None and i == 0 else "no"
        out.append(_fact("toll_gap", key, "primary", raw, primary, src, Method.regex))
        if ref is None:
            ref = (val, f"{key}|gap_km", f"another statement gives {val:.2f} km")
            continue
        out.append(_fact("toll_gap", key, "ref_km", ref[2], ref[0], src, Method.derived, [ref[1]], "km"))
        out.append(_fact("toll_gap", key, "diff_km", f"|{val} - {ref[0]}| - {GAP_TOL}",
                         round(abs(val - ref[0]) - GAP_TOL, 6), src, Method.derived, [f"{key}|gap_km", ref[1]], "km"))
    return out


# ---------------------------------------------------------------- clearances

CLEARANCE_KINDS: list[tuple[str, str]] = [
    ("eco_sensitive", r"eco[\s-]*sensitive|\besz\b"),
    ("wildlife", r"wild\s*-?\s*life|\bnbwl\b"),
    ("forest", r"forest"),
    ("environment", r"environment(?:al)?\s+clearance|^\s*ec\s*$"),
    ("railway", r"\brob\b|\brub\b|railway"),
    ("crz", r"\bcrz\b|coastal"),
    ("archaeology", r"archaeolog"),
]
CLEARANCE_NAMES = {"eco_sensitive": "Eco-sensitive zone clearance", "wildlife": "Wildlife clearance",
                   "forest": "Forest clearance", "environment": "Environmental clearance",
                   "railway": "Railway (ROB/RUB) approval", "crz": "CRZ clearance",
                   "archaeology": "Archaeology clearance"}


def clearance_answer(text: str) -> str | None:
    t = _clean(text).lower()
    if not t or re.fullmatch(r"n\.?\s*/?\s*a\.?|[-–—]+|nil|not\s+applicable", t):
        return None
    if re.search(r"\bnot\b[^.]{0,30}?\b(?:required|needed|necessary)\b|\bno\s+clearance\b", t) or re.fullmatch(r"no\.?", t):
        return "no"
    if re.fullmatch(r"yes\.?", t) or re.search(
            r"\brequired\b|under\s+process|proposal|submitted|applied|to\s+be\s+obtained|\bobtained\b|granted", t):
        return "yes"
    return None


def parse_clearances(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    seen: dict = {}
    for tid, page, rows in table_rows(fi):
        if not rows or not any(names.match("table.clearance_header", c.text) for c in rows[0]):
            continue
        ans_col = next((c.src.col for c in rows[0] if names.match("table.clearance_answer", c.text)), None)
        for r in rows[1:]:
            cells = r[1:] if r and re.fullmatch(r"\d+\.?", r[0].text) else r
            if len(cells) < 2:
                continue
            kind = next((k for k, rx in CLEARANCE_KINDS if re.search(rx, cells[0].text, re.I)), None)
            if kind is None:
                continue
            ans_cell = next((c for c in cells if c.src.col == ans_col), None) if ans_col is not None else cells[-1]
            if ans_cell is None or ans_cell is cells[0]:
                continue
            ans = clearance_answer(ans_cell.text)
            if ans is None:
                continue
            key = _unique(seen, f"{fi.doc_type.value}:CLR#{kind}")
            out.append(_fact("clearance", key, "kind", cells[0].text, kind, cells[0].src))
            out.append(_fact("clearance", key, "name", cells[0].text, CLEARANCE_NAMES[kind], cells[0].src))
            out.append(_fact("clearance", key, "required", ans_cell.text, ans, ans_cell.src))
            if kind == "environment":
                for c in cells[1:]:
                    m = re.search(r"length\s+(?:of\s+)?(?:about\s+|approx\.?\s+)?" + NUM + r"\s*km", c.text, re.I)
                    if m:
                        out.append(_fact("clearance", key, "length_km", m.group(1), float(m.group(1)), c.src,
                                         Method.regex, unit="km"))
                        break
    return out
