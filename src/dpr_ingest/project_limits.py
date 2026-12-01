"""The project's design chainage range, read from the DPR's own title lines ("Design Chainage km 116+670 to km 172+900",
"Design Ch. 116+670 to Design Ch. 172+900"). It bounds the sanity check on design chainages; when no document states
it, that check is skipped rather than borrowing another project's range."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

import pymupdf

from .inventory import FileInfo
from .models import Fact, Method, Source
from .models import Verification as V
from .verify import exact_hits

EXTRACTOR_VER = "limits-0.1"
_CH = r"(\d{1,4})\s*\+\s*(\d{3})"
# 'design' must name the range: an existing-chainage range is a different system
RANGE = re.compile(r"design\s+ch(?:ainage|\.)?\s*(?:km\.?\s*)?" + _CH + r"\s*(?:to|–|-)\s*"
                   r"(?:design\s+ch(?:ainage|\.)?\s*)?(?:km\.?\s*)?" + _CH, re.I)
PAGES = 15  # title lines sit on the first pages or repeat in page headers after the cover and contents


def _km(a: str, b: str) -> float:
    return int(a) + int(b) / 1000


def _facts(fi: FileInfo, group: str, m: re.Match, src_a: Source, src_b: Source) -> list[Fact]:
    key = f"{fi.doc_type.value}:LIMITS@{group}"
    out = []
    for fld, raw, val, src in (("start_km", f"{m.group(1)}+{m.group(2)}", _km(m.group(1), m.group(2)), src_a),
                               ("end_km", f"{m.group(3)}+{m.group(4)}", _km(m.group(3), m.group(4)), src_b)):
        out.append(Fact(record_type="project_limits", record_key=key, field=fld, value_raw=raw, value_norm=val,
                        unit="km", sources=[src], method=Method.regex, extractor_ver=EXTRACTOR_VER))
    return out


def limit_facts(fi: FileInfo) -> list[Fact]:
    """The first stated design chainage range in a document, cited to where it is printed."""
    if fi.path.suffix.lower() == ".pptx":
        from pptx import Presentation
        for n, slide in enumerate(Presentation(str(fi.path)).slides, start=1):
            if n > PAGES:
                break
            for k, shape in enumerate(slide.shapes, start=1):
                if not shape.has_text_frame:
                    continue
                m = RANGE.search(" ".join(shape.text_frame.text.split()))
                if m:
                    src = Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=n, slide=n,
                                 section=f"Slide {n}", table_id=f"s{n}_sh{k}", text_snippet=m.group(0))
                    return _facts(fi, f"s{n}", m, src, src)
        return []
    if fi.path.suffix.lower() != ".pdf":
        return []
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            if pno > PAGES:
                break
            m = RANGE.search(" ".join(page.get_text().split()))
            if not m:
                continue
            srcs = []
            for raw in (f"{m.group(1)}+{m.group(2)}", f"{m.group(3)}+{m.group(4)}"):
                hits = exact_hits(page, raw)
                if not hits:
                    break
                srcs.append(Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=pno,
                                   bbox=tuple(round(v, 2) for v in hits[0]), text_snippet=raw))
            if len(srcs) == 2:
                return _facts(fi, f"p{pno}", m, *srcs)
    finally:
        doc.close()
    return []


def choose_limits(facts: list[Fact]) -> tuple[float, float] | None:
    """The range most documents state (verified values only); None when none is stated."""
    pairs: dict[str, dict[str, float]] = {}
    for f in facts:
        if f.record_type == "project_limits" and f.verification == V.verified:
            pairs.setdefault(f.record_key, {})[f.field] = float(f.value_norm)
    votes = Counter((round(p["start_km"], 3), round(p["end_km"], 3)) for p in pairs.values()
                    if "start_km" in p and "end_km" in p and p["start_km"] < p["end_km"])
    return votes.most_common(1)[0][0] if votes else None


def package_limits(db: Path | str) -> tuple[float, float] | None:
    """choose_limits over a built package DB (read-only; a missing DB states nothing)."""
    db = Path(db)
    if not db.exists():
        return None
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT record_key, field, value_norm_json FROM facts WHERE record_type='project_limits' "
                           "AND verification='verified' AND superseded_by IS NULL").fetchall()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    facts = [Fact(record_type="project_limits", record_key=k, field=f, value_raw=str(json.loads(v)),
                  value_norm=json.loads(v), sources=[Source(file_id="-", file_name="-", doc_type="unknown")],
                  method=Method.regex, verification=V.verified, extractor_ver=EXTRACTOR_VER) for k, f, v in rows]
    return choose_limits(facts)


def range_lengths(facts: list[Fact]) -> list[Fact]:
    """Each document's design length implied by its own stated range (end - start), as a project_length record that
    links with the lengths the documents state (checklist B5)."""
    pairs: dict[str, dict[str, Fact]] = {}
    for f in facts:  # verify these together with the range facts: a derived value is checked through its inputs
        if f.record_type == "project_limits":
            pairs.setdefault(f.record_key, {})[f.field] = f
    out = []
    for key, p in pairs.items():
        if "start_km" not in p or "end_km" not in p:
            continue
        s, e = p["start_km"], p["end_km"]
        doc = key.split(":", 1)[0]
        lkey = f"{doc}:LEN#design@range"
        inputs = [f"{key}|start_km", f"{key}|end_km"]
        srcs = [s.sources[0], e.sources[0]]
        span = round(float(e.value_norm) - float(s.value_norm), 3)
        for fld, raw, val in (("kind", f"{e.value_raw} - {s.value_raw}", "design"),
                              ("name", f"{e.value_raw} - {s.value_raw}", "design length"),
                              ("length_km", f"{e.value_raw} - {s.value_raw}", span)):
            out.append(Fact(record_type="project_length", record_key=lkey, field=fld, value_raw=raw, value_norm=val,
                            unit="km" if fld == "length_km" else None, sources=srcs, method=Method.derived,
                            inputs=inputs, extractor_ver=EXTRACTOR_VER))
    return out
