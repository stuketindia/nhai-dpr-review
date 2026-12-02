"""Counts of structures and facilities per document, from the records the document's own parsers read, so they can be
compared with the counts the Main Report and the presentation state (feature_count records, linked by kind).
Spec: docs/superpowers/specs/2026-12-02-structures-facilities-design.md

A structure listed twice in one document (a summary table and a detailed one) is counted once: repeats of one type
within MERGE_KM of each other are the same structure."""
from __future__ import annotations

import re
from collections import defaultdict

from ..inventory import FileInfo
from ..models import Fact, Method
from .summary import NAMES, _fact

MERGE_KM = 0.05
STRUCTURE_KIND = {"BOX_CULVERT": "box_culvert", "CULVERT": "box_culvert", "PIPE_CULVERT": "pipe_culvert",
                  "MNB": "minor_bridge", "MJB": "major_bridge", "VUP": "vup", "LVUP": "lvup", "SVUP": "svup",
                  "PUP": "pup", "FOB": "fob", "FLYOVER": "flyover", "ROB": "rob"}
FACILITY_KIND = {"bus_bay": "bus_bay", "bus_shelter": "bus_shelter", "truck_layby": "truck_layby",
                 "toll_plaza": "toll_plaza"}
STATED_BUS_BAYS = re.compile(r"\bbus[\s-]*bays?\s+shall\s+be\s+provided\s+at\s+(\d+)\s+locations?\b", re.I)


def _records(facts: list[Fact], rtype: str) -> dict[str, dict[str, Fact]]:
    out: dict[str, dict[str, Fact]] = defaultdict(dict)
    for f in facts:
        if f.record_type == rtype:
            out[f.record_key][f.field] = f
    return out


def _km(f: Fact | None) -> float | None:
    if f is None:
        return None
    if isinstance(f.value_norm, (int, float)) and not isinstance(f.value_norm, bool):
        return float(f.value_norm)
    m = re.search(r"(\d{1,3})\s*\+\s*(\d{3})", f.value_raw or "")
    return int(m.group(1)) + int(m.group(2)) / 1000 if m else None


def _count_fact(doc: str, kind: str, members: list[dict[str, Fact]], type_field: str, what: str) -> list[Fact]:
    key = f"{doc}:FEAT#{kind}@{what}"
    srcs = [m[type_field].sources[0] for m in members[:6]]
    inputs = [f"{m[type_field].record_key}|{type_field}" for m in members]
    raw = f"{len(members)} {what} of this kind"
    return [_fact("feature_count", key, "kind", raw, kind, srcs, Method.derived, inputs),
            _fact("feature_count", key, "name", raw, NAMES[kind], srcs, Method.derived, inputs),
            _fact("feature_count", key, "count", raw, len(members), srcs, Method.derived, inputs)]


def structure_counts(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """Structures of each kind this document lists, repeats merged."""
    by_kind: dict[str, list[tuple[float | None, dict]]] = defaultdict(list)
    for r in _records(facts, "structure").values():
        t = r.get("structure_type")
        kind = STRUCTURE_KIND.get(str(t.value_norm)) if t else None
        if kind:
            by_kind[kind].append((_km(r.get("ch_km")), r))
    out: list[Fact] = []
    for kind, items in by_kind.items():
        distinct: list[tuple[float | None, dict]] = []
        for km, r in sorted(items, key=lambda x: (x[0] is None, x[0] or 0)):
            if km is not None and any(k is not None and abs(k - km) <= MERGE_KM for k, _ in distinct):
                continue
            distinct.append((km, r))
        out += _count_fact(fi.doc_type.value, kind, [r for _, r in distinct], "structure_type", "structures")
    return out


def facility_counts(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """Facilities of each kind this document lists (one per row and side), and a stated 'Bus bays shall be provided at
    N locations' where the document lists no bus bay rows."""
    by_kind: dict[str, list[dict]] = defaultdict(list)
    for r in _records(facts, "facility").values():
        k = FACILITY_KIND.get(str(r["kind"].value_norm)) if "kind" in r else None
        if k:
            by_kind[k].append(r)
    out: list[Fact] = []
    for kind, members in by_kind.items():
        out += _count_fact(fi.doc_type.value, kind, members, "kind", "facilities")
    if "bus_bay" not in by_kind and fi.path.suffix.lower() == ".pdf":
        from .project_facts import texts
        for t in texts(fi):
            m = STATED_BUS_BAYS.search(t.text)
            if m:
                src = t.locate(m.group(1), "us Bay")
                if src is not None:
                    key = f"{fi.doc_type.value}:FEAT#bus_bay@stated"
                    out += [_fact("feature_count", key, "kind", m.group(1), "bus_bay", src, Method.regex),
                            _fact("feature_count", key, "name", m.group(1), NAMES["bus_bay"], src, Method.regex),
                            _fact("feature_count", key, "count", m.group(1), int(m.group(1)), src, Method.regex)]
                    break
    return out


def tcs_covered_length(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """The design length a TCS schedule assigns cross sections to: the sum of its segment lengths, as a
    project_length record (checklist B5)."""
    segs = [f for f in facts if f.record_type == "tcs_segment" and f.field == "length_m"
            and isinstance(f.value_norm, (int, float)) and not isinstance(f.value_norm, bool)]
    if not segs:
        return []
    key = f"{fi.doc_type.value}:LEN#design@tcs"
    total = round(sum(float(f.value_norm) for f in segs) / 1000, 3)
    srcs = [f.sources[0] for f in segs[:6]]
    inputs = [f"{f.record_key}|length_m" for f in segs]
    raw = f"sum of {len(segs)} TCS segment lengths"
    return [_fact("project_length", key, "kind", raw, "design", srcs, Method.derived, inputs),
            _fact("project_length", key, "name", raw, "design length", srcs, Method.derived, inputs),
            _fact("project_length", key, "length_km", raw, total, srcs, Method.derived, inputs, "km")]
