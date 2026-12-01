"""Lengths of road inside eco-sensitive zones, reserved forest and wildlife sanctuaries, as stated in the Main Report
and the presentation. Each statement says its basis: the EXISTING highway, or the PROJECT (proposed) length; lengths
are compared only on the same basis and kind. Spec: docs/superpowers/specs/2026-12-02-structures-facilities-design.md"""
from __future__ import annotations

import re

from ..inventory import FileInfo
from ..models import Fact, Method
from .project_facts import _cell_with, texts
from .summary import _fact, _unique, table_rows

ENV_LEN = re.compile(r"(\d+(?:\.\d+)?)\s*km\)?\s+of\s+(?:the\s+)?(existing|project|proposed)\s+(?:highway\s+)?"
                     r"(?:length\s+|alignment\s+)?passes\s+through\s+(?:the\s+)?"
                     # the area's name ends at its first closing word: table rows run on into the next row's label
                     r"([A-Za-z][A-Za-z\s\-]{0,40}?\b(?:Sanctuary|Zones?|Forest|Park|Area)\b)", re.I)
KINDS = [("esz", r"eco[\s-]*sensitive"), ("wildlife_sanctuary", r"wild\s*-?\s*life\s+sanctuary|national\s+park"),
         ("reserved_forest", r"reserved\s+forest"), ("protected_forest", r"protected\s+forest")]
NAMES = {"esz": "eco-sensitive zone", "wildlife_sanctuary": "wildlife sanctuary", "reserved_forest": "reserved forest",
         "protected_forest": "protected forest"}


def _kind(target: str) -> str | None:
    return next((k for k, rx in KINDS if re.search(rx, target, re.I)), None)


def parse_env_lengths(fi: FileInfo) -> list[Fact]:
    doc = fi.doc_type.value
    out: list[Fact] = []
    seen: dict = {}
    got: set = set()

    def add(kind, basis, raw, src, group):
        if (group, kind, basis, raw) in got or src is None:
            return
        got.add((group, kind, basis, raw))
        key = _unique(seen, f"{doc}:ENV#{kind}.{basis}@{group}")
        name = f"{NAMES[kind]} ({'existing highway' if basis == 'existing' else 'project length'})"
        out.append(_fact("env_length", key, "kind", raw, kind, src, Method.regex))
        out.append(_fact("env_length", key, "basis", raw, basis, src, Method.regex))
        out.append(_fact("env_length", key, "name", raw, name, src, Method.regex))
        out.append(_fact("env_length", key, "length_km", raw, float(raw), src, Method.regex, unit="km"))

    def scan(text, locate, group):
        for m in ENV_LEN.finditer(text):
            kind = _kind(m.group(3))
            if kind is None:
                continue  # a target that names no protected area ('Forest Area') is not compared
            basis = "existing" if m.group(2).lower() == "existing" else "project"
            add(kind, basis, m.group(1), locate(m.group(1), "km"), group)

    for t in texts(fi):
        scan(t.text, t.locate, t.group)
    if fi.path.suffix.lower() == ".pptx":
        for tid, page, rows in table_rows(fi):
            for i, r in enumerate(rows):
                line = " | ".join(c.text for c in r)
                scan(line, lambda num, anchor, r=r: (_cell_with(r, num) or r[0]).src, f"{tid}_r{i}")
    return out
