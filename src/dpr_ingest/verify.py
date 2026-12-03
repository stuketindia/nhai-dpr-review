"""Re-check every value against its source before it is stored.

verified    = the raw value is really at the cited place and passes sanity limits
needs_check = probably a reading problem (near-miss, single OCR read) or an implausible value
failed      = the value is not where we say it is -> never stored as a fact
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
import pymupdf

from .models import ChainageSystem, Fact, Method, Source, Verification as V
from .normalize import is_numeric_field

CHAINAGE_FIELDS = {"ch_km", "ch_km_alt", "from_km", "to_km", "hip_km", "start_km", "end_km", "pvi_km",
                   "applies_from_km", "applies_to_km"}
RANGES = {"total_span_m": (1, 200), "clearance_m": (2, 10), "radius_m": (15, 20000)}
DESIGN_SPEEDS = {20, 30, 40, 50, 60, 65, 80, 100, 120}
NEAR_PAD = 20.0


@dataclass
class VerifyContext:
    paths: dict[str, Path]  # file_id -> path
    limits: tuple[float, float] | None = None  # the DPR's stated design chainage range (see project_limits)
    input_status: dict[str, V] = field(default_factory=dict)  # "record_key|field" -> status
    _pdfs: dict = field(default_factory=dict, repr=False)
    _wbs: dict = field(default_factory=dict, repr=False)
    _wbf: dict = field(default_factory=dict, repr=False)
    _ppts: dict = field(default_factory=dict, repr=False)
    _kml: dict = field(default_factory=dict, repr=False)
    _symbols: dict = field(default_factory=dict, repr=False)

    def symbols(self, file_id: str, page: int) -> list:
        """Signs on a page, detected afresh at the verifier's own resolution (not the parser's)."""
        if (file_id, page) not in self._symbols:  # first sign of this file: detect every page at once, in parallel
            from .parsers.symbols import VERIFY_DPI, detect_pages
            found = detect_pages(self.paths[file_id], range(len(self.pdf(file_id))), VERIFY_DPI)
            self._symbols.update({(file_id, p + 1): syms for p, syms in found.items()})
        return self._symbols.get((file_id, page), [])

    def kml_names(self, file_id: str) -> list[str | None]:
        if file_id not in self._kml:
            from .parsers.alignment import placemark_names
            self._kml[file_id] = placemark_names(self.paths[file_id])
        return self._kml[file_id]

    def pptx(self, file_id: str):
        if file_id not in self._ppts:
            from pptx import Presentation
            self._ppts[file_id] = Presentation(str(self.paths[file_id]))
        return self._ppts[file_id]

    def xlsx_formulas(self, file_id: str):
        if file_id not in self._wbf:
            self._wbf[file_id] = openpyxl.load_workbook(self.paths[file_id], data_only=False)
        return self._wbf[file_id]

    def pdf(self, file_id: str) -> pymupdf.Document:
        if file_id not in self._pdfs:
            self._pdfs[file_id] = pymupdf.open(self.paths[file_id])
        return self._pdfs[file_id]

    def xlsx(self, file_id: str):
        if file_id not in self._wbs:
            self._wbs[file_id] = openpyxl.load_workbook(self.paths[file_id], data_only=True)
        return self._wbs[file_id]

    def close(self) -> None:
        for d in self._pdfs.values():
            d.close()
        self._pdfs.clear(); self._wbs.clear(); self._wbf.clear(); self._ppts.clear(); self._kml.clear()


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip()


MIN_INSIDE = 0.6  # a word counts as "in the box" only if >= 60% of its area is inside


def words_in(page: pymupdf.Page, bbox, pad: float) -> str:
    """Text of the words that lie (mostly) inside bbox+pad, in reading order.

    PyMuPDF's clip= keeps any word that merely touches the rectangle, which would let a
    badly placed box pass. We require most of each word to be inside instead."""
    r = pymupdf.Rect(bbox) + (-pad, -pad, pad, pad)
    out = []
    for w in page.get_text("words", clip=r):
        wr = pymupdf.Rect(w[:4])
        area = wr.get_area()
        if area <= 0 or (wr & r).get_area() / area >= MIN_INSIDE:
            out.append(w)
    out.sort(key=lambda w: (w[5], w[6], w[7]))  # block, line, word order
    return " ".join(w[4] for w in out)


def _token_in(h: str, n: str) -> bool:
    """n occurs in h as whole tokens: '130+250' is not in '130+2500', '10' is not in '100', '5.5' not in '5.50'."""
    rx = rf"(?<![\w+])(?<!\d\.){re.escape(n)}(?![\w+])(?!\.\d)"
    return re.search(rx, h) is not None


def text_found(haystack: str, needle: str) -> bool:
    h, n = _collapse(haystack), _collapse(needle)
    return bool(n) and (_token_in(h, n) or _token_in(h.replace(" ", ""), n.replace(" ", "")))


def exact_hits(page: pymupdf.Page, raw: str, clip=None) -> list[pymupdf.Rect]:
    """page.search_for, minus hits that are only part of a longer token (e.g. '10' inside '100')."""
    return [h for h in page.search_for(raw, clip=clip) if text_found(words_in(page, h, 1.5), raw)]


def _check_pdf(src: Source, raw: str, ctx: VerifyContext) -> tuple[V, str] | None:
    page = ctx.pdf(src.file_id)[src.page - 1]
    if text_found(words_in(page, src.bbox, 2.0), raw):
        return None
    if text_found(words_in(page, src.bbox, NEAR_PAD), raw):
        return (V.needs_check, "text_not_in_bbox_near")
    return (V.failed, "text_not_in_bbox")


def cell_matches(value, raw: str) -> bool:
    if value is None:
        return raw.strip() == ""
    if str(value).strip() == raw.strip():
        return True
    try:
        return abs(float(value) - float(raw)) <= 1e-9 * max(1.0, abs(float(value)))
    except (TypeError, ValueError):
        return False


def _check_excel(src: Source, raw: str, ctx: VerifyContext, formula: bool = False) -> tuple[V, str] | None:
    wb = ctx.xlsx_formulas(src.file_id) if formula else ctx.xlsx(src.file_id)
    names = {n.strip().lower(): n for n in wb.sheetnames}
    ws = wb[names[src.sheet.strip().lower()]]
    return None if cell_matches(ws[src.cell].value, raw) else (V.failed, "cell_mismatch")


def _check_pptx(src: Source, raw: str, ctx: VerifyContext) -> tuple[V, str] | None:
    """Re-open the deck and compare with the cell the parser cited (slide, table 'sN_tK', row, col)."""
    slide = ctx.pptx(src.file_id).slides[src.slide - 1]
    tables = [s for s in slide.shapes if getattr(s, "has_table", False) and s.has_table]
    k = int(src.table_id.rsplit("_t", 1)[1]) - 1
    if k >= len(tables):
        return (V.failed, "table_not_found")
    text = tables[k].table.cell(src.row, src.col).text
    return None if text_found(text, raw) else (V.failed, "text_not_in_cell")


def _check_pptx_shape(src: Source, raw: str, ctx: VerifyContext) -> tuple[V, str] | None:
    """Re-open the deck and look for the value in the text box the parser cited ('sN_shK': shape K of slide N)."""
    shapes = list(ctx.pptx(src.file_id).slides[src.slide - 1].shapes)
    k = int(src.table_id.rsplit("_sh", 1)[1]) - 1
    if k >= len(shapes) or not shapes[k].has_text_frame:
        return (V.failed, "shape_not_found")
    return None if text_found(shapes[k].text_frame.text, raw) else (V.failed, "text_not_in_shape")


def _check_source(src: Source, raw: str, ctx: VerifyContext, formula: bool = False) -> tuple[V, str] | None:
    if src.slide and src.table_id and src.row is not None and src.col is not None:
        return _check_pptx(src, raw, ctx)
    if src.slide and src.table_id and "_sh" in src.table_id:
        return _check_pptx_shape(src, raw, ctx)
    if src.sheet and src.cell:
        return _check_excel(src, raw, ctx, formula)
    if src.page and src.bbox:
        return _check_pdf(src, raw, ctx)
    if src.section and src.section.startswith(KML_PLACEMARK):
        return _check_kml(src, raw, ctx)
    return None  # pptx/whole-page sources: nothing finer to check


KML_PLACEMARK = "KML placemark "


def _check_kml(src: Source, raw: str, ctx: VerifyContext) -> tuple[V, str] | None:
    """The cited placemark (1-based, in file order) carries this name."""
    try:
        idx = int(src.section[len(KML_PLACEMARK):])
    except ValueError:
        return (V.failed, "bad_placemark_ref")
    names = ctx.kml_names(src.file_id)
    if not 1 <= idx <= len(names) or names[idx - 1] is None or _collapse(names[idx - 1]) != _collapse(raw):
        return (V.failed, "text_not_in_placemark")
    return None


def _plausibility(f: Fact, ctx: VerifyContext) -> tuple[V, str] | None:
    v = f.value_norm
    if is_numeric_field(f.field) and (v is None or isinstance(v, bool) or not isinstance(v, (int, float))):
        return (V.needs_check, "unparseable")
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return None
    if f.field in CHAINAGE_FIELDS:
        if f.chainage_system == ChainageSystem.design and ctx.limits and not (ctx.limits[0] <= v <= ctx.limits[1]):
            return (V.needs_check, "out_of_project_limits")
        return None
    if f.field in RANGES:
        lo, hi = RANGES[f.field]
        if not (lo <= v <= hi):
            return (V.needs_check, f"implausible_{f.field}")
    if f.field == "design_speed_kmph" and int(v) not in DESIGN_SPEEDS:
        return (V.needs_check, "implausible_design_speed_kmph")
    return None


def verify(f: Fact, ctx: VerifyContext) -> Fact:
    out = f.model_copy(deep=True)

    def done(status: V, reason: str = "") -> Fact:
        out.verification, out.reason = status, reason
        return out

    if f.method == Method.file_metadata:
        if ctx.paths[f.sources[0].file_id].name != f.value_raw:
            return done(V.failed, "file_name_mismatch")
    elif f.method == Method.pdf_metadata:
        src = f.sources[0]
        if not src.page or f.field not in ("width_pt", "height_pt"):
            return done(V.failed, "unsupported_pdf_metadata")
        page = ctx.pdf(src.file_id)[src.page - 1]
        value = page.rect.width if f.field == "width_pt" else page.rect.height
        if not cell_matches(value, f.value_raw) or not cell_matches(value, str(f.value_norm)):
            return done(V.failed, "page_dimension_mismatch")
    elif f.method == Method.derived:
        statuses = [ctx.input_status.get(ref, V.needs_check) for ref in f.inputs]
        if not statuses or any(s != V.verified for s in statuses):
            return done(V.needs_check, "derived_from_unverified")
    elif f.method == Method.symbol:
        from .parsers.symbols import found_at
        src = f.sources[0]
        if not src.page or not src.bbox or not found_at(ctx.symbols(src.file_id, src.page), f.value_raw, src.bbox):
            return done(V.failed, "symbol_not_found_again")
    elif f.method == Method.joined:
        parts = f.value_raw.split(" | ")
        if len(parts) != len(f.sources):
            return done(V.failed, "joined_parts_mismatch")
        for part, src in zip(parts, f.sources):
            r = _check_source(src, part, ctx)
            if r:
                return done(*r)
    else:
        r = _check_source(f.sources[0], f.value_raw, ctx, formula=f.method == Method.excel_formula)
        if r:
            return done(*r)

    r = _plausibility(f, ctx)
    if r:
        return done(*r)
    if f.method in (Method.ocr, Method.vision) and "double_read" not in f.reason:
        return done(V.needs_check, "single_read")
    return done(V.verified, f.reason if "double_read" in f.reason else "")
