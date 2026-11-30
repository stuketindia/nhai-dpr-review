"""Plan & Profile drawings -> h_curve facts from the curve labels CAD writes next to each HIP.

The labels are real (often rotated) text, so values are copied, not read from pixels. Each label
line becomes one fact whose source box is that line's box. Lines are grouped to a HIP by distance."""
from __future__ import annotations

import math
import re
from collections import Counter

import pymupdf

from ..inventory import FileInfo
from ..models import ChainageSystem, Fact, Method, Source
from ..normalize import map_structure_type, parse_chainage, parse_spans
from ..models import StructureType

EXTRACTOR_VER = "pdf-drawings-0.1"
GROUP_RADIUS_PT = 60.0

ANCHOR = re.compile(r"HIP\s*CH\.?\s*([\d]+\+[\d.]+)\s*KM", re.I)
LABELS: list[tuple[str, re.Pattern, str]] = [
    ("radius_m", re.compile(r"^R\s*=\s*([\d.]+)\s*m$"), "m"),
    ("curve_length_m", re.compile(r"^Lc\s*=\s*([\d.]+)\s*m$"), "m"),
    ("ls_in_m", re.compile(r"^Ls1\s*=\s*([\d.]+)\s*m$"), "m"),
    ("ls_out_m", re.compile(r"^Ls2\s*=\s*([\d.]+)\s*m$"), "m"),
    ("design_speed_kmph", re.compile(r"^Design Speed\s*\(V\)\s*=\s*(\d+)\s*km/h$", re.I), "km/h"),
    ("e_pct", re.compile(r"^e\s*\(%\)\s*=\s*([\d.]+)$"), "%"),
    ("deflection", re.compile(r"^Δ\s*=\s*(.+)$"), None),
]


def _lines(page: pymupdf.Page) -> list[tuple[str, pymupdf.Rect]]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = re.sub(r"\s+", " ", "".join(s["text"] for s in ln["spans"])).strip()
            if t:
                out.append((t, pymupdf.Rect(ln["bbox"])))
    return out


def _dist(a: pymupdf.Rect, b: pymupdf.Rect) -> float:
    dx = max(a.x0 - b.x1, b.x0 - a.x1, 0)
    dy = max(a.y0 - b.y1, b.y0 - a.y1, 0)
    return (dx * dx + dy * dy) ** 0.5


def parse_plan_profile(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    seen: set[tuple[str, str]] = set()
    doc = pymupdf.open(fi.path)
    try:
        for pno in range(1, len(doc) + 1):
            page = doc[pno - 1]
            lines = _lines(page)
            anchors = [(m, r) for t, r in lines if (m := ANCHOR.search(t))]
            for m, ar in anchors:
                raw_ch = m.group(1)
                key = f"{fi.doc_type.value}:HIP@{raw_ch}"
                if (key, "hip_km") in seen:
                    continue  # same HIP repeated on an overlapping sheet: keep the first mention
                facts = [_fact(fi, pno, key, "hip_km", m.group(0), ar, parse_chainage(raw_ch), "km", design=True)]
                # labels nearest to this anchor, but never closer to another anchor
                for t, r in lines:
                    if _dist(r, ar) > GROUP_RADIUS_PT:
                        continue
                    if any(_dist(r, other) < _dist(r, ar) for _, other in anchors if other != ar):
                        continue
                    for fld, rx, unit in LABELS:
                        lm = rx.match(t)
                        if lm:
                            v = lm.group(1)
                            norm = v if fld == "deflection" else (int(v) if fld == "design_speed_kmph" else float(v))
                            facts.append(_fact(fi, pno, key, fld, t, r, norm, unit))
                            break
                for f in facts:
                    if (f.record_key, f.field) not in seen:
                        seen.add((f.record_key, f.field))
                        out.append(f)
    finally:
        doc.close()
    return out


def _fact(fi, pno, key, fld, raw, rect, norm, unit, design=False) -> Fact:
    return Fact(record_type="h_curve", record_key=key, field=fld, value_raw=raw, value_norm=norm, unit=unit,
                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                                bbox=tuple(round(v, 2) for v in rect), table_id=f"p{pno}", text_snippet=raw)],
                method=Method.regex, chainage_system=ChainageSystem.design if design else None,
                extractor_ver=EXTRACTOR_VER)


# ---------- structure labels: "TYPE: MNB" / "CHAINAGE: 117+585" / "SPAN: 4X8m" ----------
_TYPE = re.compile(r"^TYPE\s*:\s*(.+)$", re.I)
_CH = re.compile(r"^CHAINAGE\s*:\s*([\d]+\s*\+\s*[\d.]+)", re.I)
_SPAN = re.compile(r"^SPAN\s*:\s*(.+)$", re.I)
STRUCT_RADIUS_PT = 40.0


def parse_pp_structures(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    seen: set[str] = set()
    doc = pymupdf.open(fi.path)
    try:
        for pno in range(1, len(doc) + 1):
            lines = _lines(doc[pno - 1])
            types = [(m, r, t) for t, r in lines if (m := _TYPE.match(t))]
            chs = [(m, r, t) for t, r in lines if (m := _CH.match(t))]
            spans = [(m, r, t) for t, r in lines if (m := _SPAN.match(t))]
            for tm, tr, ttext in types:
                near = lambda cands: min(((m, r, t) for m, r, t in cands if _dist(r, tr) <= STRUCT_RADIUS_PT),
                                         key=lambda x: _dist(x[1], tr), default=None)
                ch, sp = near(chs), near(spans)
                stype = map_structure_type(tm.group(1))
                if ch is None or stype == StructureType.OTHER:
                    continue
                raw_ch = re.sub(r"\s+", "", ch[0].group(1))
                key = f"{fi.doc_type.value}:{stype.value}@{raw_ch}"
                if key in seen:
                    continue  # same structure repeated on an overlapping sheet: first mention kept
                seen.add(key)
                out.append(_sfact(fi, pno, key, "structure_type", ttext, tr, stype.value))
                out.append(_sfact(fi, pno, key, "ch_km", ch[2], ch[1], parse_chainage(raw_ch), "km", design=True))
                if sp:
                    out.append(_sfact(fi, pno, key, "span_arrangement", sp[2], sp[1], sp[0].group(1).strip()))
                    parsed = parse_spans(sp[0].group(1))
                    if parsed:
                        ref = [f"{key}|span_arrangement"]
                        out.append(_sfact(fi, pno, key, "span_count", sp[2], sp[1], parsed["span_count"],
                                          method=Method.derived, inputs=ref))
                        out.append(_sfact(fi, pno, key, "total_span_m", sp[2], sp[1], parsed["total_span_m"], "m",
                                          method=Method.derived, inputs=ref))
                        out.append(_sfact(fi, pno, key, "min_span_m", sp[2], sp[1], min(parsed["spans_m"]), "m",
                                          method=Method.derived, inputs=ref))
    finally:
        doc.close()
    return out


def _sfact(fi, pno, key, fld, raw, rect, norm, unit=None, design=False, method=Method.regex, inputs=None) -> Fact:
    return Fact(record_type="structure", record_key=key, field=fld, value_raw=raw, value_norm=norm, unit=unit,
                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                                bbox=tuple(round(v, 2) for v in rect), table_id=f"p{pno}", text_snippet=raw)],
                method=method, chainage_system=ChainageSystem.design if design else None,
                inputs=inputs or [], extractor_ver=EXTRACTOR_VER)


# ---------- TCS drawings: component widths from the dimension chain ----------
_TCS_CODE = re.compile(r"^TCS\s*-\s*(\d+)\s*\(?\s*([A-Z])?\s*\)?$")  # 'TCS-1', 'TCS-7 (A)', 'TCS- 9 (A)', 'TCS-11(A)'
_DIM = re.compile(r"^\d{3,5}$")
COMPONENTS = {  # label word that anchors the component -> field
    "carriageway_mm": re.compile(r"^CARR?IA?GEWAY$", re.I),
    "paved_shoulder_mm": re.compile(r"^PAVED$", re.I),
    "earthen_shoulder_mm": re.compile(r"^EARTHEN$", re.I),
}
PAIR_MAX_PT = 60.0
PLAUSIBLE_MM = {"carriageway_mm": (3000, 15000), "paved_shoulder_mm": (500, 3500), "earthen_shoulder_mm": (500, 3500)}


def _dimension_chain(lines: list[tuple[str, pymupdf.Rect]]) -> tuple[list[tuple[str, pymupdf.Rect]], str] | None:
    """The longest run of mm numbers lined up in one column (or row): the drawing's dimension chain."""
    dims = [(t, r) for t, r in lines if _DIM.match(t) and r.get_area() > 0]
    best, axis = [], ""
    for t0, r0 in dims:
        col = [(t, r) for t, r in dims if abs(r.x0 - r0.x0) < 4]  # same column -> chain runs along y
        row = [(t, r) for t, r in dims if abs(r.y0 - r0.y0) < 4]  # same row -> chain runs along x
        if len(col) > len(best):
            best, axis = col, "y"
        if len(row) > len(best):
            best, axis = row, "x"
    return (best, axis) if len(best) >= 3 else None


def _chains(lines: list[tuple[str, pymupdf.Rect]]) -> list[tuple[list[tuple[str, pymupdf.Rect]], str]]:
    """Every dimension chain on the sheet: 3+ mm numbers lined up in one column (axis y) or one row (axis x)."""
    dims = [(t, r) for t, r in lines if _DIM.match(t) and r.get_area() > 0]
    out, seen = [], set()
    for t0, r0 in dims:
        for axis, same in (("y", lambda r: abs(r.x0 - r0.x0) < 4), ("x", lambda r: abs(r.y0 - r0.y0) < 4)):
            members = [(t, r) for t, r in dims if same(r)]
            sig = (axis, tuple(sorted(id(r) for _, r in members)))
            if len(members) >= 3 and sig not in seen:
                seen.add(sig)
                out.append((members, axis))
    return out


def parse_tcs_sections(fi: FileInfo) -> list[Fact]:
    """Component widths of each TCS sheet. Each label is paired with the dimension chain line closest to it (sheets
    can carry a main-road and a service-road chain), then with the number on that chain nearest along the chain."""
    out: list[Fact] = []
    doc = pymupdf.open(fi.path)
    try:
        for pno in range(1, len(doc) + 1):
            lines = [(t, r) for t, r in _lines(doc[pno - 1]) if r.get_area() > 0]
            code = next(((t, r, _TCS_CODE.match(t)) for t, r in lines if _TCS_CODE.match(t)), None)
            chains = _chains(lines)
            if not code or not chains:
                continue
            norm = f"TCS-{code[2].group(1)}{code[2].group(2) or ''}"  # same spelling as the TCS schedule
            key = f"tcs_drawing:{norm}@p{pno}"
            facts = [_tfact(fi, pno, key, "tcs_code", code[0], code[1], norm)]
            for field, rx in COMPONENTS.items():
                per_side = []  # each label occurrence (left / right half of the section) gets its own number
                for ar in (r for t, r in lines if rx.match(t)):
                    best = None
                    for members, axis in chains:
                        along = (lambda r: (r.y0 + r.y1) / 2) if axis == "y" else (lambda r: (r.x0 + r.x1) / 2)
                        across = (lambda r: (r.x0 + r.x1) / 2) if axis == "y" else (lambda r: (r.y0 + r.y1) / 2)
                        for t, r in members:
                            d_along = abs(along(r) - along(ar))
                            if d_along > PAIR_MAX_PT:
                                continue
                            # nearest chain line first (in 5 pt bands, so a hair's difference can't win),
                            # then the number centred on the label along that line
                            score = (round(abs(across(r) - across(ar)) / 5), d_along)
                            if best is None or score < best[0]:
                                best = (score, t, r)
                    if best:
                        per_side.append(best)
                lo, hi = PLAUSIBLE_MM[field]
                per_side = [b for b in per_side if lo <= int(b[1]) <= hi]  # outside: not reported, left for a person
                if per_side:
                    best = min(per_side, key=lambda b: b[0])  # the label sitting most squarely on its number
                    facts.append(_tfact(fi, pno, key, field, best[1], best[2], int(best[1]), unit="mm"))
            if len(facts) > 1:
                out += facts
    finally:
        doc.close()
    return out


def _tfact(fi, pno, key, fld, raw, rect, norm, unit=None) -> Fact:
    return Fact(record_type="tcs_section", record_key=key, field=fld, value_raw=raw, value_norm=norm, unit=unit,
                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                                bbox=tuple(round(v, 2) for v in rect), table_id=f"p{pno}",
                                section="dimension paired with its label by position" if unit else "TCS title",
                                text_snippet=raw)],
                method=Method.regex, extractor_ver=EXTRACTOR_VER)


# ---------- located features on plan sheets: "TRUCK LAY-BYE", "BUS BAY" ... ----------
# A label carries no chainage of its own. We place it between the two nearest chainage marks along the alignment
# (the plan view's 50/100 m marks, not the profile's straight grid band) and keep only labels that sit alongside
# that stretch. The chainage is derived from the label and the two marks, which are all cited.
FEATURES = [(re.compile(r"^TRUCK$", re.I), re.compile(r"^LAY", re.I), "drawing_truck_layby"),
            (re.compile(r"^BUS$", re.I), re.compile(r"^(BAY|SHELTER|STOP)", re.I), "drawing_bus_shelter")]
_MARK = re.compile(r"^\d{2,3}\+\d{3}$")
GRID_MIN = 10          # this many marks on one straight line = the profile's chainage band, not the alignment
ALONG = (-0.25, 1.25)  # the label must sit alongside the segment between the two marks
MAX_OFF = 2.0          # ... and within 2 segment lengths of it


def _mark_km(s: str) -> float:
    a, b = s.split("+")
    return int(a) + int(b) / 1000


def _place(marks, p) -> tuple[float, tuple, tuple] | None:
    near = sorted(marks, key=lambda m: math.dist(p, m[:2]))
    if len(near) < 2:
        return None
    a = near[0]
    b = next((m for m in near[1:] if abs(m[2] - a[2]) > 1e-6), None)
    if b is None:
        return None
    (ax, ay), (bx, by) = a[:2], b[:2]
    seg = math.dist(a[:2], b[:2])
    if seg < 1:
        return None
    t = ((p[0] - ax) * (bx - ax) + (p[1] - ay) * (by - ay)) / seg ** 2
    off = abs((bx - ax) * (ay - p[1]) - (ax - p[0]) * (by - ay)) / seg
    if not (ALONG[0] <= t <= ALONG[1]) or off > MAX_OFF * seg:
        return None
    return a[2] + t * (b[2] - a[2]), a, b


def parse_pp_features(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            words = page.get_text("words")
            raw_marks = [((w[0] + w[2]) / 2, (w[1] + w[3]) / 2, _mark_km(w[4]), w) for w in words if _MARK.match(w[4])]
            if not raw_marks:
                continue
            xs = Counter(round(m[0]) for m in raw_marks)
            ys = Counter(round(m[1]) for m in raw_marks)
            marks = [m for m in raw_marks if xs[round(m[0])] < GRID_MIN and ys[round(m[1])] < GRID_MIN
                     and round(m[2] * 1000) % 50 == 0]
            n = 0
            for i, w in enumerate(words):
                for first, second, kind in FEATURES:
                    if not first.match(w[4]):
                        continue
                    nxt = next((v for v in words[i + 1:i + 4] if second.match(v[4])
                                and abs(v[0] - w[0]) < 40 and 0 <= v[1] - w[1] < 40), None)
                    if nxt is None:
                        continue
                    label = pymupdf.Rect(w[:4]) | pymupdf.Rect(nxt[:4])
                    placed = _place(marks, ((label.x0 + label.x1) / 2, (label.y0 + label.y1) / 2))
                    if placed is None:
                        continue  # a legend entry or a label away from the alignment: no chainage claimed
                    km, a, b = placed
                    n += 1
                    key = f"{fi.doc_type.value}:FEAT#p{pno}.{n}"
                    text = f"{w[4]} {nxt[4]}"
                    ma, mb = pymupdf.Rect(a[3][:4]), pymupdf.Rect(b[3][:4])
                    out += [
                        _ffact(fi, pno, key, "label", text, label, text),
                        _ffact(fi, pno, key, "mark_a_km", a[3][4], ma, a[2], "km", design=True),
                        _ffact(fi, pno, key, "mark_b_km", b[3][4], mb, b[2], "km", design=True),
                    ]
                    why = f"{km:.3f} (label placed between the marks {a[3][4]} and {b[3][4]})"
                    refs = [f"{key}|label", f"{key}|mark_a_km", f"{key}|mark_b_km"]
                    for fld in ("from_km", "to_km"):
                        out.append(_ffact(fi, pno, key, fld, why, label, round(km, 3), "km", design=True,
                                          method=Method.derived, inputs=refs))
                    out.append(_ffact(fi, pno, key, "kind", text, label, kind, method=Method.derived,
                                      inputs=[f"{key}|label"]))
    finally:
        doc.close()
    return out


def _ffact(fi, pno, key, fld, raw, rect, norm, unit=None, design=False, method=Method.regex, inputs=None) -> Fact:
    return Fact(record_type="listed_section", record_key=key, field=fld, value_raw=str(raw), value_norm=norm,
                unit=unit, sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                                           bbox=tuple(round(v, 2) for v in rect), table_id=f"p{pno}",
                                           text_snippet=str(raw)[:200])],
                method=method, inputs=inputs or [], chainage_system=ChainageSystem.design if design else None,
                extractor_ver=EXTRACTOR_VER)


# ---------- facility labels with their own chainage: "PROP. CH.: 121+150" + "BUS SHELTER (LHS)" ----------
_PROP_CH = re.compile(r"^(?:PROP(?:OSED)?\.?\s*)?CH(?:AINAGE)?\.?\s*[:\-–]*\s*(\d{2,3}\s*\+\s*\d{3}(?:\.\d+)?)\s*$",
                      re.I)  # 'PROP. CH.: 121+150', 'PROPOSED CH:- 124+570', 'CHAINAGE 126+000'
_FAC_KIND = [(re.compile(r"BUS\s*SHELTER", re.I), "bus_shelter"), (re.compile(r"BUS[\s-]*BAY", re.I), "bus_bay"),
             (re.compile(r"TRUCK\s*LAY", re.I), "truck_layby")]
_SIDE = re.compile(r"\((LHS|RHS|BOTH)\)", re.I)
FAC_PAIR_PT = 30.0  # the chainage line and the facility line are printed next to each other


def parse_rf_facilities(fi: FileInfo) -> list[Fact]:
    """A facility label that carries its own chainage ('PROP. CH.' = proposed, i.e. design chainage). Labels
    without a chainage next to them are not given one."""
    out: list[Fact] = []
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            lines = _lines(page)
            kinds = [(t, r, k) for t, r in lines for pat, k in _FAC_KIND if pat.search(t)]
            n = 0
            for t, r in lines:
                m = _PROP_CH.match(t.strip())
                if not m:
                    continue
                near = sorted(((_dist(r, kr), kt, kr, k) for kt, kr, k in kinds), key=lambda x: x[0])
                if not near or near[0][0] > FAC_PAIR_PT:
                    continue
                _, kt, kr, kind = near[0]
                n += 1
                key = f"{fi.doc_type.value}:FAC#{kind}.p{pno}.{n}"
                src = lambda txt, rect: [Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                                                bbox=tuple(round(v, 2) for v in rect), table_id=f"p{pno}",
                                                text_snippet=txt)]
                out.append(Fact(record_type="facility", record_key=key, field="ch_km", value_raw=t.strip(),
                                value_norm=parse_chainage(m.group(1).replace(" ", "")), unit="km", sources=src(t, r),
                                method=Method.regex, chainage_system=ChainageSystem.design,
                                extractor_ver=EXTRACTOR_VER))
                out.append(Fact(record_type="facility", record_key=key, field="kind", value_raw=kt.strip(),
                                value_norm=kind, sources=src(kt, kr), method=Method.regex, extractor_ver=EXTRACTOR_VER))
                s = _SIDE.search(kt)
                if s:
                    out.append(Fact(record_type="facility", record_key=key, field="side", value_raw=kt.strip(),
                                    value_norm=s.group(1).upper(), sources=src(kt, kr), method=Method.regex,
                                    extractor_ver=EXTRACTOR_VER))
    finally:
        doc.close()
    return out


# ---------- pavement layer labels on TCS drawings: "40 mm BC", "250 mm REINFORCED WMM", "230mm PQC" ----------
_LAYER_LABEL = re.compile(r"^(\d{2,3})\s*mm\s+(?:REINFORCED\s+)?(BC|DBM|WMM|GSB|PQC|DLC)\b", re.I)


def parse_tcs_layers(fi: FileInfo) -> list[Fact]:
    """One record per page and (layer, thickness) label; the label line is the source."""
    out: list[Fact] = []
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            seen: set[tuple[str, int]] = set()
            for t, r in _lines(page):
                m = _LAYER_LABEL.match(t.strip())
                if not m:
                    continue
                layer, mm = m.group(2).lower(), int(m.group(1))
                if (layer, mm) in seen:
                    continue
                seen.add((layer, mm))
                key = f"{fi.doc_type.value}:LAYER#p{pno}.{layer}{mm}"
                src = [Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                              bbox=tuple(round(v, 2) for v in r), table_id=f"p{pno}", text_snippet=t)]
                out.append(Fact(record_type="tcs_layer", record_key=key, field="layer", value_raw=t.strip(),
                                value_norm=layer, sources=src, method=Method.regex, extractor_ver=EXTRACTOR_VER))
                out.append(Fact(record_type="tcs_layer", record_key=key, field="thickness_mm", value_raw=t.strip(),
                                value_norm=mm, unit="mm", sources=src, method=Method.regex,
                                extractor_ver=EXTRACTOR_VER))
    finally:
        doc.close()
    return out
