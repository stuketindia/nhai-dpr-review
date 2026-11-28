"""Plan & Profile drawings -> h_curve facts from the curve labels CAD writes next to each HIP.

The labels are real (often rotated) text, so values are copied, not read from pixels. Each label
line becomes one fact whose source box is that line's box. Lines are grouped to a HIP by distance."""
from __future__ import annotations

import re

import pymupdf

from ..inventory import FileInfo
from ..models import ChainageSystem, Fact, Method, Source
from ..normalize import parse_chainage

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
                key = f"plan_profile:HIP@{raw_ch}"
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
