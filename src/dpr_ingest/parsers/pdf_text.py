"""Page text -> search chunks (for officer search/chat), each with its page, box, section and chainages."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator

import pymupdf

from ..inventory import FileInfo
from ..models import Chunk
from ..normalize import parse_chainage

MAX_CHARS = 1200
CHAINAGE_RX = re.compile(r"\b\d{2,3}\+\d{3}(?:\.\d+)?\b")
_HEADING = re.compile(r"^\d+(\.\d+){0,3}\.?\s+[A-Z]")


def find_chainages(text: str) -> list[float]:
    out = []
    for m in CHAINAGE_RX.finditer(text):
        v = parse_chainage(m.group(0))
        if v is not None and v not in out:
            out.append(v)
    return out


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _repeated_lines(doc: pymupdf.Document) -> set[str]:
    """Lines (e.g. running headers) that appear on more than half the pages."""
    if len(doc) < 4:
        return set()
    seen: Counter = Counter()
    for page in doc:
        seen.update({_clean(l) for l in page.get_text().splitlines() if _clean(l)})
    return {l for l, n in seen.items() if n > len(doc) / 2}


def chunks(fi: FileInfo, pages: list[int] | None = None) -> Iterator[Chunk]:
    doc = pymupdf.open(fi.path)
    try:
        skip = _repeated_lines(doc)
        section = ""
        for pno in pages or range(1, len(doc) + 1):
            page = doc[pno - 1]
            buf: list[str] = []
            box: pymupdf.Rect | None = None
            for b in page.get_text("blocks", sort=True):
                if b[6] != 0:  # image block
                    continue
                lines = [_clean(l) for l in b[4].splitlines()]
                lines = [l for l in lines if l and l not in skip]
                if not lines:
                    continue
                text = " ".join(lines)
                if _HEADING.match(text) and len(text) < 140:
                    section = text
                if buf and sum(len(x) for x in buf) + len(text) > MAX_CHARS:
                    yield _make(fi, pno, box, section, buf)
                    buf, box = [], None
                while len(text) > MAX_CHARS:  # one very long block
                    yield _make(fi, pno, pymupdf.Rect(b[:4]), section, [text[:MAX_CHARS]])
                    text = text[MAX_CHARS:]
                buf.append(text)
                box = pymupdf.Rect(b[:4]) if box is None else box | pymupdf.Rect(b[:4])
            if buf:
                yield _make(fi, pno, box, section, buf)
    finally:
        doc.close()


def _make(fi, pno, box, section, buf) -> Chunk:
    text = " ".join(buf)
    return Chunk(file_id=fi.file_id, page=pno, bbox=tuple(round(v, 2) for v in box) if box else None,
                 section=section or None, text=text, chainages=find_chainages(text))
