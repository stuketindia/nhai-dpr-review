"""Signs read from a drawing by shape and colour (computer vision), and the sign schedule of a cost workbook.

A road furniture drawing draws its signs as coloured shapes, not as text, and often over a satellite photo. The page
is copied, its raster images are removed, and the rest is rendered; signs are then found by colour masks, connected
components and shape measures that do not change with rotation (signs are drawn turned to follow the road):

- chevron        yellow and black board, elongation 1.3 to 1.8, at least 18 % black inside its box
- hazard_marker  yellow and black stripes, elongation 3 or more
- red_triangle   red outline whose radius, taken all round its centre, has three peaks
- red_ring       hollow red outline whose radius is the same all round
Anything else of a sign's size is "unclassified": counted and reported, never guessed.

Every size is a physical size in PDF points (a sign on a drawing sheet is roughly 8 to 40 pt across), so the same
measures hold at any rendering resolution. Spec: docs/superpowers/specs/2026-12-03-drawing-vision-design.md"""
from __future__ import annotations

import math
import os
import re
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import openpyxl
import pymupdf

from ..inventory import FileInfo
from ..models import Fact, Method, Source
from .summary import _fact, _unique

DPI = 150  # parser resolution; verification re-detects at VERIFY_DPI
VERIFY_DPI = 200
KINDS = ("chevron", "hazard_marker", "red_triangle", "red_ring")
NAMES = {"chevron": "Chevron signs", "hazard_marker": "Object hazard markers",
         "red_triangle": "Red-bordered triangular signs (cautionary/warning)",
         "red_ring": "Red-ringed circular signs (mandatory/regulatory)",
         "unclassified": "Sign-sized symbols not classified"}

# physical sizes, PDF points
YELLOW_MIN_AREA_PT2 = 13.0   # a yellow board smaller than this is a speck of a hatch or a label
YELLOW_MAX_SIDE_PT = 38.0    # larger yellow areas are fills (a shaded strip), not one sign
RED_MIN_AREA_PT2 = 18.0
RED_MIN_SIDE_PT = 8.5        # red text glyphs are thinner than a sign outline
RED_MAX_SIDE_PT = 43.0       # larger red outlines are table frames
JOIN_PT = 1.45               # yellow parts closer than this belong to one board (a chevron splits its yellow)
SECTORS = 72


@dataclass(frozen=True)
class Symbol:
    kind: str
    bbox: tuple[float, float, float, float]  # unrotated PDF points, the text layer's space


# ---------------------------------------------------------------- rendering

def render_clean(page: pymupdf.Page, dpi: int = DPI) -> np.ndarray:
    """The page rendered as it is displayed, without its raster images (a photo under the drawing), as RGB."""
    tmp = pymupdf.open()
    try:
        tmp.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
        p = tmp[0]
        for xref in {i["xref"] for i in p.get_image_info(xrefs=True) if i.get("xref")}:
            p.delete_image(xref)
        pix = p.get_pixmap(dpi=dpi, alpha=False, colorspace=pymupdf.csRGB)
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).astype(np.int16)
    finally:
        tmp.close()


# ---------------------------------------------------------------- components

def _components(mask: np.ndarray) -> list[list[tuple[int, int, int]]]:
    """8-connected components of a boolean mask, as lists of row runs (y, x_start, x_end)."""
    parent: list[int] = []

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    runs: list[tuple[int, int, int]] = []
    prev: list[int] = []
    for y in np.flatnonzero(mask.any(axis=1)):
        if prev and runs[prev[0]][0] != y - 1:
            prev = []
        d = np.diff(np.concatenate(([0], mask[y].view(np.int8), [0])))
        cur = []
        for s, e in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            rid = len(runs)
            runs.append((int(y), int(s), int(e)))
            parent.append(rid)
            cur.append(rid)
            for pid in prev:
                _, ps, pe = runs[pid]
                if ps <= e and pe >= s:
                    a, b = find(rid), find(pid)
                    if a != b:
                        parent[a] = b
        prev = cur
    groups: dict[int, list] = defaultdict(list)
    for rid, run in enumerate(runs):
        groups[find(rid)].append(run)
    return list(groups.values())


def _box(runs) -> tuple[int, int, int, int, int]:
    y0 = min(r[0] for r in runs)
    y1 = max(r[0] for r in runs) + 1
    x0 = min(r[1] for r in runs)
    x1 = max(r[2] for r in runs)
    return x0, y0, x1, y1, sum(r[2] - r[1] for r in runs)


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy or dx:
                out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] |= \
                    mask[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def _elongation(mask: np.ndarray) -> float:
    ys, xs = np.nonzero(mask)
    if len(xs) < 5:
        return 99.0
    ev = np.linalg.eigvalsh(np.cov(np.vstack([xs, ys])))
    return float(np.sqrt(ev[1] / max(ev[0], 1e-6)))


def _radius_profile(runs) -> np.ndarray:
    pts = np.array([(y, x) for (y, s, e) in runs for x in range(s, e)], float)
    dy, dx = pts[:, 0] - pts[:, 0].mean(), pts[:, 1] - pts[:, 1].mean()
    sector = ((np.arctan2(dy, dx) + np.pi) / (2 * np.pi) * SECTORS).astype(int) % SECTORS
    prof = np.zeros(SECTORS)
    np.maximum.at(prof, sector, np.hypot(dy, dx))
    return prof


def _red_kind(runs, area: int, w: int, h: int) -> str:
    prof = _radius_profile(runs)
    if (prof == 0).sum() > 6:  # open shape (a bracket, a line): not a closed sign outline
        return "unclassified"
    sm = np.convolve(np.concatenate([prof[-3:], prof, prof[:3]]), np.ones(5) / 5, "same")[3:-3]
    cv = sm.std() / sm.mean()
    peaks = sum(1 for i in range(SECTORS)
                if sm[i] >= sm[i - 1] and sm[i] > sm[(i + 1) % SECTORS] and sm[i] > sm.mean() * 1.08)
    if cv < 0.06 and area / (w * h) <= 0.6:
        return "red_ring"
    if peaks == 3 and cv > 0.12:
        return "red_triangle"
    return "unclassified"


def detect(rgb: np.ndarray, dpi: int) -> list[tuple[str, tuple[int, int, int, int]]]:
    """(kind, pixel box) of every sign-sized symbol in a rendered page."""
    px = dpi / 72.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    yellow = (r > 200) & (g > 150) & (b < 90) & (r - b > 130)
    black = (r < 70) & (g < 70) & (b < 70)
    red = (r > 180) & (g < 90) & (b < 90)
    out = []
    join = max(1, round(JOIN_PT * px))
    for runs in _components(_dilate(yellow, join)):
        x0, y0, x1, y1, _ = _box(runs)
        x0, y0, x1, y1 = x0 + join, y0 + join, x1 - join, y1 - join
        if x1 <= x0 or y1 <= y0:
            continue
        sub, blk = yellow[y0:y1, x0:x1], black[y0:y1, x0:x1]
        if sub.sum() < YELLOW_MIN_AREA_PT2 * px * px or max(x1 - x0, y1 - y0) > YELLOW_MAX_SIDE_PT * px:
            continue
        e = _elongation(sub | blk)
        if 1.3 <= e <= 1.8 and blk.mean() >= 0.18:
            kind = "chevron"
        elif e >= 3 and blk.mean() >= 0.1:
            kind = "hazard_marker"
        elif blk.mean() < 0.05:
            continue  # a plain yellow shape (a kilometre stone's cap): not a sign
        else:
            kind = "unclassified"
        out.append((kind, (x0, y0, x1, y1)))
    for runs in _components(red):
        x0, y0, x1, y1, area = _box(runs)
        w, h = x1 - x0, y1 - y0
        if (area < RED_MIN_AREA_PT2 * px * px or min(w, h) < RED_MIN_SIDE_PT * px
                or max(w, h) > RED_MAX_SIDE_PT * px or min(w, h) / max(w, h) < 0.8):
            continue
        out.append((_red_kind(runs, area, w, h), (x0, y0, x1, y1)))
    return out


def detect_page(page: pymupdf.Page, dpi: int = DPI) -> list[Symbol]:
    """Signs on one page, with boxes in unrotated PDF points (the text layer's coordinates)."""
    m = page.derotation_matrix
    out = []
    for kind, (x0, y0, x1, y1) in detect(render_clean(page, dpi), dpi):
        r = pymupdf.Rect(pymupdf.Point(x0, y0) * (72 / dpi) * m, pymupdf.Point(x1, y1) * (72 / dpi) * m)
        r.normalize()
        out.append(Symbol(kind, (round(r.x0, 2), round(r.y0, 2), round(r.x1, 2), round(r.y1, 2))))
    return out


def _detect_one(args: tuple[str, int, int]) -> tuple[int, list[Symbol]]:
    path, pno, dpi = args
    with pymupdf.open(path) as doc:
        return pno, detect_page(doc[pno], dpi)


def detect_pages(path, pages, dpi: int = DPI) -> dict[int, list[Symbol]]:
    """Signs on several pages (0-based), rendered in parallel: a vector drawing sheet takes most of a second to
    render, the detection itself a few hundredths."""
    jobs = [(str(path), p, dpi) for p in pages]
    if len(jobs) < 4:
        return dict(map(_detect_one, jobs))
    with ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
        return dict(pool.map(_detect_one, jobs, chunksize=2))


def found_at(symbols: list[Symbol], kind: str, bbox, pad: float = 2.0) -> bool:
    """A symbol of this kind whose centre lies in the box (verification at source)."""
    x0, y0, x1, y1 = bbox
    return any(s.kind == kind and x0 - pad <= (s.bbox[0] + s.bbox[2]) / 2 <= x1 + pad
               and y0 - pad <= (s.bbox[1] + s.bbox[3]) / 2 <= y1 + pad for s in symbols)


# ---------------------------------------------------------------- facts from a drawing

LABEL_100M = re.compile(r"^(\d{1,3})\+(\d00)$")  # the chainage labels a drawing prints along the road


def _anchors(page: pymupdf.Page) -> list[tuple[float, tuple[float, float]]]:
    return [(int(m.group(1)) + int(m.group(2)) / 1000, ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2))
            for w in page.get_text("words") if (m := LABEL_100M.match(w[4]))]


def estimate_km(centre: tuple[float, float], anchors) -> float | None:
    """A point's chainage, projected on the line between the two nearest chainage labels of different value (so a
    sign beyond the last label gets a chainage beyond it)."""
    if not anchors:
        return None
    ds = sorted(((math.dist(centre, pt), km, pt) for km, pt in anchors))
    _, a, pa = ds[0]
    other = next(((km, pt) for _, km, pt in ds if km != a), None)
    if other is None:
        return a
    b, pb = other
    vx, vy = pb[0] - pa[0], pb[1] - pa[1]
    t = ((centre[0] - pa[0]) * vx + (centre[1] - pa[1]) * vy) / (vx * vx + vy * vy)
    return a + (b - a) * t


def sheet_range(page: pymupdf.Page) -> tuple[float, float] | None:
    """The sheet's own chainage range from its title ("125+000 to 126+000"), when it states exactly one."""
    from .completeness import _RANGE
    found = list(_RANGE.finditer(" ".join(page.get_text().split())))
    if len(found) != 1:
        return None
    a, b = (int(x.split("+")[0]) + int(x.split("+")[1]) / 1000
            for x in (re.sub(r"\s+", "", found[0].group(i)) for i in (1, 2)))
    return (min(a, b), max(a, b))


def parse_drawn_signs(fi: FileInfo, pages: list[int] | None = None) -> list[Fact]:
    """One drawn_sign record per sign found at two resolutions, and one sign_count record per kind for the document.
    Neighbouring sheets overlap at their ends, so a sign is counted only on the sheet whose title range holds its
    chainage (estimated from the chainage labels printed along the road)."""
    facts: list[Fact] = []
    members: dict[str, list[Fact]] = defaultdict(list)
    seen: dict = {}
    with pymupdf.open(fi.path) as doc:
        pages = list(pages if pages is not None else range(len(doc)))
        first, again = detect_pages(fi.path, pages, DPI), detect_pages(fi.path, pages, VERIFY_DPI)
        for pno in pages:
            page = doc[pno]
            rng, anchors = sheet_range(page), _anchors(page)
            for s in first[pno]:
                if not found_at(again[pno], s.kind, s.bbox):
                    continue  # not found again at the second resolution: not kept
                key = _unique(seen, f"{fi.file_id}:p{pno + 1}:{s.kind}#1")
                src = Source(file_id=fi.file_id, file_name=fi.path.name, doc_type=fi.doc_type, page=pno + 1,
                             bbox=s.bbox, text_snippet=f"{NAMES[s.kind]}: found by shape and colour")
                f = _fact("drawn_sign", key, "kind", s.kind, s.kind, src, Method.symbol)
                facts.append(f)
                km = estimate_km(((s.bbox[0] + s.bbox[2]) / 2, (s.bbox[1] + s.bbox[3]) / 2), anchors)
                if rng is None or km is None or rng[0] <= km < rng[1]:
                    members[s.kind].append(f)
    if not facts:
        return []
    unclassified = members.get("unclassified", [])
    for kind in KINDS:
        found = members.get(kind, [])
        key = f"{fi.doc_type.value}:SIGN#{kind}@{fi.file_id}"
        srcs = [f.sources[0] for f in (found or facts)[:6]]
        inputs = [f"{f.record_key}|kind" for f in found]
        raw = f"{len(found)} {NAMES[kind].lower()} found by shape and colour, each counted on its own sheet"
        facts += [_fact("sign_count", key, "kind", raw, kind, srcs, Method.derived, inputs),
                  _fact("sign_count", key, "name", raw, NAMES[kind], srcs, Method.derived, inputs),
                  _fact("sign_count", key, "count", raw, len(found), srcs, Method.derived, inputs),
                  _fact("sign_count", key, "unclassified", f"{len(unclassified)} symbols not classified",
                        len(unclassified), srcs, Method.derived, [f"{f.record_key}|kind" for f in unclassified])]
    return facts


# ---------------------------------------------------------------- a workbook's sign schedule

HEADINGS = (("chevron", re.compile(r"\bchevron", re.I)),
            ("hazard_marker", re.compile(r"hazard\s+marker", re.I)),
            ("red_triangle", re.compile(r"\bcautionary\b|\bwarning\b", re.I)),
            ("red_ring", re.compile(r"\bmandatory\b|\bregulatory\b", re.I)))
SECTION_NO = re.compile(r"^[IVX]+(?:\s*-\s*[IVX]+)?$")
SIGNS_HEADER = re.compile(r"^road\s+signs?$", re.I)
NUMBER_HEADER = re.compile(r"^(?:number|nos?\.?)$", re.I)
TOTAL = re.compile(r"^total\b", re.I)


def _schedule_header(ws) -> tuple[int, int, list[int]] | None:
    """(header row, sign-name column, number columns) of a sign schedule: a row naming "Road Signs" and "Number"."""
    for row in ws.iter_rows(max_row=min(ws.max_row, 30)):
        label = [c.column for c in row if isinstance(c.value, str) and SIGNS_HEADER.match(c.value.strip())]
        nums = [c.column for c in row if isinstance(c.value, str) and NUMBER_HEADER.match(c.value.strip())]
        if label and nums:
            return row[0].row, label[0], nums
    return None


def parse_sign_schedule(fi: FileInfo) -> list[Fact]:
    """The total of each sign category in a workbook's sign schedule (its section's "Total:" row)."""
    out: list[Fact] = []
    seen: dict = {}
    wb = openpyxl.load_workbook(fi.path, data_only=True, read_only=False)
    try:
        for ws in wb.worksheets:
            head = _schedule_header(ws)
            if not head:
                continue
            hrow, lcol, ncols = head
            kind = heading = None
            for row in ws.iter_rows(min_row=hrow + 1):
                cells = {c.column: c for c in row}
                no, lab = cells.get(lcol - 1), cells.get(lcol)
                text = lab.value.strip() if lab is not None and isinstance(lab.value, str) else ""
                if no is not None and isinstance(no.value, str) and SECTION_NO.match(no.value.strip()):
                    kind = next((k for k, rx in HEADINGS if rx.search(text)), None)
                    heading = lab if kind else None
                elif TOTAL.match(text) and kind and heading is not None:
                    num = next((cells[c] for c in sorted(ncols, reverse=True)
                                if c in cells and isinstance(cells[c].value, (int, float))
                                and not isinstance(cells[c].value, bool)), None)
                    if num is not None:
                        key = _unique(seen, f"{fi.doc_type.value}:SIGNS#{kind}@{ws.title}")

                        def src(c):
                            return Source(file_id=fi.file_id, file_name=fi.path.name, doc_type=fi.doc_type,
                                          sheet=ws.title, cell=c.coordinate, text_snippet=str(c.value))
                        out += [_fact("sign_count", key, "kind", heading.value, kind, src(heading), Method.excel_cell),
                                _fact("sign_count", key, "name", heading.value, NAMES[kind], src(heading),
                                      Method.excel_cell),
                                _fact("sign_count", key, "count", str(num.value), num.value, src(num),
                                      Method.excel_cell)]
                    kind = heading = None
    finally:
        wb.close()
    return out
