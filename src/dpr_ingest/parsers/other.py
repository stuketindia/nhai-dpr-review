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
    """All (lon, lat) pairs in the KML's <coordinates> elements, in file order."""
    if fi.path.suffix.lower() == ".kml":
        kml = fi.path.read_text(errors="ignore")
    else:
        with zipfile.ZipFile(fi.path) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".kml"))
            kml = z.read(name).decode("utf-8", errors="ignore")
    pts = []
    for block in re.findall(r"<coordinates>(.*?)</coordinates>", kml, re.S):
        for tok in block.split():
            parts = tok.split(",")
            if len(parts) >= 2:
                try:
                    pts.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    pass
    return pts
