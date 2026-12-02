"""Cited presence statements, drawing titles and sheet formats; no project-specific layouts."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import pymupdf
import yaml

from ..inventory import FileInfo
from ..models import ChainageSystem, DocType, Fact, Method, Source
from .pdf_drawings import _lines
from .summary import table_rows

VERSION = "completeness-0.1"
_FUTURE = re.compile(r"\b(?:shall|must|to\s+be|measurements?\s+required)\b", re.I)
_ABSENT = re.compile(r"\bnot\s+(?:yet\s+)?(?:available|provided|included|submitted|supplied|found|prepared)\b", re.I)
_NEGATIVE_PREFIX = re.compile(r"\b(?:no|without)\s+(?:(?:a|the|any)\s+)?$", re.I)
_CONTENTS = re.compile(r"table\s+of\s+contents|list\s+of\s+(?:figures|tables)|\.{5,}", re.I)
_RANGE = re.compile(r"\b(\d{1,4}\s*\+\s*\d{3})\s+to\s+(\d{1,4}\s*\+\s*\d{3})\b", re.I)


@lru_cache(maxsize=1)
def vocabulary() -> dict:
    return yaml.safe_load((Path(__file__).parents[1] / "report_items.yaml").read_text())


def item_matches(kind: str, text: str) -> bool:
    text = " ".join(text.split())
    return not (_FUTURE.search(text) or _ABSENT.search(text)) and any(
        not _negated(kind, text, m.start())
        for p in vocabulary()[kind]["patterns"] for m in re.finditer(p, text, re.I))


def _negated(kind: str, text: str, start: int) -> bool:
    # "No railway crossing" is itself the required statement; other absent items are not evidence of supply.
    return kind != "level_crossings" and bool(_NEGATIVE_PREFIX.search(text[:start]))


def _source(fi, page, pno, raw):
    hits = page.search_for(raw)
    if not hits:
        return None
    box = pymupdf.Rect(hits[0])
    # Wrapped phrases yield several rectangles; all parts must verify inside their union.
    for h in hits[1:]:
        box |= h
    return Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                  bbox=tuple(round(v, 2) for v in box), text_snippet=raw[:200])


def _make(key, rtype, field, raw, norm, sources, method=Method.regex, inputs=None, unit=None):
    return Fact(record_type=rtype, record_key=key, field=field, value_raw=str(raw), value_norm=norm,
                sources=sources if isinstance(sources, list) else [sources], method=method,
                inputs=inputs or [], unit=unit, extractor_ver=VERSION)


def parse_report_items(fi: FileInfo) -> list[Fact]:
    """First substantive statement per kind per file. Drawing features/legends are never layout titles."""
    if fi.ext != ".pdf":
        return []
    out, found = [], set()
    drawing = fi.doc_type in (DocType.plan_profile, DocType.tcs_drawing, DocType.road_furniture, DocType.unknown)
    with pymupdf.open(fi.path) as doc:
        for pno, page in enumerate(doc, 1):
            text = " ".join(page.get_text().split())
            if _CONTENTS.search(text):
                continue
            lines = _lines(page) if drawing else []
            for kind, entry in vocabulary().items():
                if kind in found or (not entry.get("drawing") and fi.doc_type.value not in entry.get("docs", ["main_report"])):
                    continue  # a statement kind is looked for only in the documents it names (Main Report by default)
                candidates = []
                if entry.get("drawing"):
                    # A short standalone title, or the text directly following TITLE in a CAD title block.
                    candidates = [t for t, _ in lines if len(t) < 120]
                    candidates += [m.group(1) for m in re.finditer(r"\bTITLE\s*:\s*(.{1,100})", text, re.I)]
                else:
                    for pattern in entry["patterns"]:
                        for m in re.finditer(pattern, text, re.I):
                            context = text[m.start():m.end() + 60]
                            if _FUTURE.search(context) or _ABSENT.search(context) or _negated(kind, text, m.start()):
                                continue  # a requirement to supply an item is not the item itself
                            raw = m.group(0)
                            # A bounded prose expression must not end halfway through a word or decimal.
                            if m.end() < len(text) and raw[-1:].isalnum() and (
                                    text[m.end()].isalnum() or text[m.end()] in ".+"):
                                raw = raw.rsplit(" ", 1)[0]
                            candidates.append(raw)
                raw = next((t for t in candidates if item_matches(kind, t)), None)
                src = _source(fi, page, pno, raw) if raw else None
                if src is None:
                    continue
                found.add(kind)
                key = f"{fi.doc_type.value}:{fi.file_id}:ITEM#{kind}"
                for fld, value in (("kind", kind), ("name", entry["name"]), ("found", "yes")):
                    out.append(_make(key, "report_item", fld, raw, value, src))
    if drawing:
        for kind, entry in vocabulary().items():
            if not entry.get("drawing") or kind in found or not item_matches(kind, fi.path.stem.replace("_", " ")):
                continue
            src = Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=1,
                         section="Supplied drawing filename", text_snippet=fi.name)
            key = f"{fi.doc_type.value}:{fi.file_id}:ITEM#{kind}"
            for fld, val in (("kind", kind), ("name", entry["name"]), ("found", "yes")):
                out.append(_make(key, "report_item", fld, fi.name, val, src, Method.file_metadata))
    return out


def parse_existing_row_lengths(fi: FileInfo) -> list[Fact]:
    """ROW width-band lengths and a separately stated existing length, in the same summary table."""
    out = []
    for tid, _, rows in table_rows(fi):
        band = length = None
        for row in rows:
            if len(row) < 2:
                continue
            for i, c in enumerate(row[:-1]):
                if re.fullmatch(r"existing\s+(?:right[\s-]+of[\s-]+way|ROW)", c.text, re.I):
                    band = row[i + 1]
                if re.fullmatch(r"existing\s+length\s*[,:(]?\s*(?:km)?\s*\)?", c.text, re.I):
                    length = row[i + 1]
        if band is None or length is None:
            continue
        values = re.findall(r"\bin\s+(\d+(?:\.\d+)?)\s*km\s+length\b", band.text, re.I)
        stated = re.fullmatch(r"(\d+(?:\.\d+)?)\s*km", length.text, re.I)
        if len(values) < 2 or stated is None:
            continue
        key = f"{fi.doc_type.value}:{fi.file_id}:ROW#{tid}"
        total, existing = sum(map(float, values)), float(stated.group(1))
        out.append(_make(key, "existing_row_length", "band_statement", band.text, band.text, band.src))
        out.append(_make(key, "existing_row_length", "existing_km", length.text, existing, length.src, unit="km"))
        out.append(_make(key, "existing_row_length", "bands_km", " + ".join(values), round(total, 6), band.src,
                         Method.derived, [f"{key}|band_statement"], "km"))
        out.append(_make(key, "existing_row_length", "difference_km", f"{total:g} vs {existing:g}",
                         round(abs(total - existing), 6), [band.src, length.src], Method.derived,
                         [f"{key}|bands_km", f"{key}|existing_km"], "km"))
    return out


def _paper(width, height):
    # ISO 216 dimensions in PDF points, orientation-independent, allowing conversion/rounding.
    for name, a, b in (("A3", 842, 1191), ("A2", 1191, 1684), ("A1", 1684, 2384)):
        if all(abs(x - y) <= y * 0.02 for x, y in zip(sorted((width, height)), (a, b))):
            return name
    return "Unrecognised"


def parse_drawing_sheets(fi: FileInfo) -> list[Fact]:
    """Every P&P page, including covers: unreadable scales/ranges stay absent for outcome counts."""
    out = []
    patterns = {
        "scale_h": r"\b(?:HOR(?:IZONTAL)?|H)\s*[:=]?\s*1\s*:\s*(\d{2,5})\b",
        "scale_v": r"\b(?:VER(?:TICAL)?|V)\s*[:=]?\s*(?:1\s*:\s*)?(\d{2,5})\b",
        "plan_scale": r"\bPLAN\s*:\s*1\s*:\s*(\d{2,5})\b",
    }
    with pymupdf.open(fi.path) as doc:
        for pno, page in enumerate(doc, 1):
            key = f"{fi.doc_type.value}:{fi.file_id}:SHEET#{pno}"
            src = Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                         section="PDF page dimensions")
            width, height = page.rect.width, page.rect.height
            for fld, value in (("width_pt", width), ("height_pt", height)):
                out.append(_make(key, "drawing_sheet", fld, str(value), value, src, Method.pdf_metadata, unit="pt"))
            refs = [f"{key}|width_pt", f"{key}|height_pt"]
            paper = _paper(width, height)
            for fld, val in (("page", pno), ("name", f"Sheet {pno}"), ("paper", paper),
                             ("paper_size", int(paper[1:]) if paper.startswith("A") else None)):
                out.append(_make(key, "drawing_sheet", fld, str(val), val, src, Method.derived, refs))
            text = " ".join(page.get_text().split())
            for fld, rx in patterns.items():
                m = re.search(rx, text, re.I)
                evidence = _source(fi, page, pno, m.group(0)) if m else None
                if evidence:
                    out.append(_make(key, "drawing_sheet", fld, m.group(0), int(m.group(1)), evidence))
            ranges = list(_RANGE.finditer(text))
            if len(ranges) == 1:
                m = ranges[0]
                values = []
                for fld, raw in (("from_km", m.group(1)), ("to_km", m.group(2))):
                    km, metres = re.sub(r"\s+", "", raw).split("+")
                    value = int(km) + int(metres) / 1000
                    evidence = _source(fi, page, pno, raw)
                    if evidence:
                        f = _make(key, "drawing_sheet", fld, raw, value, evidence, unit="km")
                        f.chainage_system = ChainageSystem.design
                        out.append(f)
                        values.append(value)
                if len(values) == 2:
                    out.append(_make(key, "drawing_sheet", "span_km", m.group(0), round(abs(values[1] - values[0]), 6),
                                     _source(fi, page, pno, m.group(0)), Method.derived,
                                     [f"{key}|from_km", f"{key}|to_km"], "km"))
    return out
