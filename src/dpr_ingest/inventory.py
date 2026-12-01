"""Find every file in a DPR package, fingerprint it and decide what kind of document it is."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from .models import DocType

TEXT_PAGE_MIN_CHARS = 50
# a page "needs reading as an image" when pictures cover much of it and its own text is sparse
IMAGE_COVER_MIN = 0.30
IMAGE_PAGE_MAX_CHARS = 400
SUPPORTED = {".pdf", ".xlsx", ".xlsm", ".pptx", ".kmz", ".kml", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}

# first match wins; order matters ("tcs schedule" before "tcs")
_NAME_RULES: list[tuple[str, DocType]] = [
    ("schedule a", DocType.schedule_a), ("schedule b", DocType.schedule_b),
    ("schedule c", DocType.schedule_c), ("schedule d", DocType.schedule_d),
    ("tcs schedule", DocType.tcs_schedule), ("tcs", DocType.tcs_drawing),
    ("plan & profile", DocType.plan_profile), ("plan and profile", DocType.plan_profile),
    ("road furniture", DocType.road_furniture), ("curve report", DocType.curve_report),
    ("cost estimate", DocType.cost_estimate), ("main report", DocType.main_report),
    ("pavement", DocType.pavement_report), ("traffic", DocType.traffic_report),
]
_TEXT_RULES: list[tuple[str, DocType]] = [
    ("schedule-a", DocType.schedule_a), ("schedule-b", DocType.schedule_b),
    ("schedule-c", DocType.schedule_c), ("schedule-d", DocType.schedule_d),
    ("detailed project report", DocType.main_report), ("pavement design", DocType.pavement_report),
    ("traffic survey", DocType.traffic_report),
]


@dataclass
class FileInfo:
    file_id: str
    path: Path
    name: str
    ext: str
    doc_type: DocType
    sha256: str
    pages: int | None = None
    text_pages: list[int] = field(default_factory=list)      # 1-based
    scanned_pages: list[int] = field(default_factory=list)   # 1-based
    sheets: list[str] | None = None


def classify(name: str, first_page_text: str) -> DocType:
    n = name.lower()
    if n.endswith(".pptx"):
        return DocType.presentation
    if n.endswith((".kmz", ".kml")):
        return DocType.alignment
    # Specific volume titles precede broad terms such as "design" or "report".
    volume_titles = [
        (r"\bdrainage\s+design\s+report\b", DocType.drainage_report),
        (r"\bengineering\s+report\b", DocType.engineering_report),
        (r"\b(?:sub[\s-]*soil\s+exploration|geo[\s-]*technical(?:\s+(?:investigation|exploration))?)\s+report\b",
         DocType.geotech_report),
        (r"\b(?:field(?:\s+and\s+design\s+input)?\s+data|design\s+input\s+data)\s+(?:appendix|volume)\b",
         DocType.field_data_volume),
        (r"\bplan\s*(?:and|&)\s*profile\b", DocType.plan_profile),
        (r"\btypical\s+cross[\s-]*sections?\b", DocType.tcs_drawing),
        (r"\broad\s+furniture\s+drawings?\b", DocType.road_furniture),
    ]
    for title, dt in volume_titles:
        if re.search(title, n, re.I):
            return dt
    for key, dt in _NAME_RULES:
        if key in n:
            return dt
    t = first_page_text.lower()
    for title, dt in volume_titles:
        if re.search(r"^\s*" + title + r"\s*(?:$|[:(\-]|\bfor\b)", t, re.I | re.M):
            return dt
    for key, dt in _TEXT_RULES:
        if key in t:
            return dt
    return DocType.unknown


def _image_cover(page: pymupdf.Page) -> float:
    area = abs(page.rect) or 1.0
    covered = 0.0
    for img in page.get_images():
        for r in page.get_image_rects(img[0]):
            covered += abs(r & page.rect)
    return min(covered / area, 1.0)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def inspect(path: Path) -> FileInfo:
    ext = path.suffix.lower()
    sha = _sha256(path)
    fi = FileInfo(file_id=sha[:12], path=path, name=path.name, ext=ext, doc_type=DocType.unknown, sha256=sha)
    first_text = ""
    if ext == ".pdf":
        with pymupdf.open(path) as doc:
            fi.pages = len(doc)
            for i, page in enumerate(doc, start=1):
                text = page.get_text()
                if i <= 2:
                    first_text += "\n" + text
                chars = sum(1 for c in text if not c.isspace())
                if chars < IMAGE_PAGE_MAX_CHARS and _image_cover(page) >= IMAGE_COVER_MIN:
                    fi.scanned_pages.append(i)
                elif chars >= TEXT_PAGE_MIN_CHARS:
                    fi.text_pages.append(i)
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)
        fi.sheets = list(wb.sheetnames)
        wb.close()
    fi.doc_type = classify(path.name, first_text)
    if fi.doc_type == DocType.unknown:
        from . import names
        confirmed = names.approved_doctype(fi.file_id)  # an officer approved the AI's suggestion for this file
        if confirmed in {d.value for d in DocType}:
            fi.doc_type = DocType(confirmed)
    return fi


def scan(folder: Path) -> list[FileInfo]:
    paths = sorted(p for p in Path(folder).rglob("*")
                   if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith((".", "~$")))
    return [inspect(p) for p in paths]
