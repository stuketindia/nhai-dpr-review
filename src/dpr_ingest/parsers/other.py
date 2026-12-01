"""PowerPoint slides -> search chunks; KMZ alignment -> coordinate list."""
from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator

from ..inventory import FileInfo
from ..models import Chunk
from .pdf_text import find_chainages


def pptx_chunks(fi: FileInfo) -> Iterator[Chunk]:
    from pptx import Presentation

    prs = Presentation(str(fi.path))
    for n, slide in enumerate(prs.slides, start=1):
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
        text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if text:
            yield Chunk(file_id=fi.file_id, page=n, section=f"Slide {n}", text=text[:4000],
                        chainages=find_chainages(text))


def kmz_points(fi: FileInfo) -> list[tuple[float, float]]:
    """All (lon, lat) pairs in the KML's <coordinates> elements, in file order. Untrusted input: size-capped and read
    with str.find (linear), stopping at the first element left unclosed."""
    from .alignment import _between, _kml_text
    kml = _kml_text(fi.path)
    if kml is None:
        return []
    pts, pos = [], 0
    while (got := _between(kml, "<coordinates>", "</coordinates>", pos)) is not None:
        block, pos = got
        for tok in block.split():
            parts = tok.split(",")
            if len(parts) >= 2:
                try:
                    pts.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    pass
    return pts
