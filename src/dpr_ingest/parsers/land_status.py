"""Land acquisition notification status (NH Act s. 3A, 3D, 3G, 3H) from land tables: a row labelled '3A Status' /
'3D notification' with a date or 'published/approved' in its cells counts as stated; '-' or blank does not.
Read as report_item records so the existing required_item check reports what is not stated (checklist P4)."""
from __future__ import annotations

import re

from ..inventory import FileInfo
from ..models import Fact, Method
from .summary import _fact, table_rows

STAGE = re.compile(r"^\s*(?:\d+\.?\s*)?(?:section\s*)?3\s*([adgh])\b.*(?:status|notification|award)", re.I)
STATED = re.compile(r"\b(?:published|approved|notified|issued|declared|awarded)\b|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}", re.I)
NAMES = {"a": "Section 3A notification status", "d": "Section 3D notification status",
         "g": "Section 3G (award) status", "h": "Section 3H status"}


def parse_la_notifications(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    done: set[str] = set()
    for tid, page, rows in table_rows(fi):
        for r in rows:
            label = next((c for c in r if STAGE.search(c.text)), None)
            if label is None:
                continue
            stage = STAGE.search(label.text).group(1).lower()
            stated = next((c for c in r if c is not label and STATED.search(c.text)), None)
            if stated is None or stage in done or f"la_3{stage}" not in {"la_3a", "la_3d", "la_3g"}:
                continue
            done.add(stage)
            key = f"{fi.doc_type.value}:{fi.file_id}:ITEM#la_3{stage}"
            for fld, val in (("kind", f"la_3{stage}"), ("name", NAMES[stage]), ("found", "yes")):
                out.append(_fact("report_item", key, fld, stated.text, val, stated.src, Method.table_parse))
    return out
