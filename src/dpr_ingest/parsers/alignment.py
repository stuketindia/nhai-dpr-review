"""Chainage markers in the alignment KMZ: placemarks named like '116+700' with a point (checklist D13). Their first and
last labels give the design length the KMZ covers, and the distances between consecutive markers, added up, give the
length measured on the ground.

Between consecutive markers the straight-line ground distance cannot exceed the chainage difference (a chord is shorter
than its arc), so each pair also records its excess. On the sample DPR the excess runs from -15 m to +13 m and cancels
out over a few markers (the marker is the label's position, set off the centreline on curves), so a marker set off its
chainage cannot be told from a label offset: the rule on it (KMZ-MARKERS) ships switched off, limits to confirm.

The KML is untrusted input: only the first .kml entry is read, and only if its size is within MAX_KML_BYTES. It is
tokenized with str.find from a moving offset (no backtracking regex over the whole file), so a file of unclosed tags
is read in linear time, and at most MAX_PLACEMARKS placemarks are read."""
from __future__ import annotations

import math
import re
import zipfile

from pathlib import Path

from ..inventory import FileInfo
from ..models import Fact, Method, Source
from .summary import _fact

MAX_KML_BYTES = 60 * 1024 * 1024
MAX_PLACEMARKS = 200_000
NAME = re.compile(r"^\s*(\d{1,4})\s*\+\s*(\d{3})\s*$")
COORD = re.compile(r"\s*([-\d.]+)\s*,\s*([-\d.]+)")


def _placemarks(kml: str):
    """Bodies of <Placemark ...>...</Placemark> in file order; stops at the first one left unclosed."""
    pos = 0
    for _ in range(MAX_PLACEMARKS):
        i = kml.find("<Placemark", pos)
        if i < 0:
            return
        j = kml.find(">", i)
        if j < 0:
            return
        if kml[i + 10] not in "> \t\r\n/":   # '<PlacemarkX': not this tag
            pos = j + 1
            continue
        k = kml.find("</Placemark>", j)
        if k < 0:
            return
        yield kml[j + 1:k]
        pos = k + 12


def _between(body: str, start: str, end: str, frm: int = 0) -> tuple[str, int] | None:
    i = body.find(start, frm)
    if i < 0:
        return None
    j = body.find(end, i + len(start))
    return (body[i + len(start):j], j) if j >= 0 else None


def _name(body: str) -> str | None:
    got = _between(body, "<name>", "</name>")
    return got[0] if got else None


def _point(body: str) -> tuple[float, float] | None:
    p = body.find("<Point")
    got = _between(body, "<coordinates>", "</coordinates>", p) if p >= 0 else None
    m = COORD.match(got[0]) if got else None
    return (float(m.group(1)), float(m.group(2))) if m else None


def _kml_text(path: Path) -> str | None:
    if path.suffix.lower() == ".kml":
        return path.read_text(errors="ignore") if path.stat().st_size <= MAX_KML_BYTES else None
    with zipfile.ZipFile(path) as z:
        entry = next((i for i in z.infolist() if i.filename.lower().endswith(".kml")), None)
        if entry is None or entry.file_size > MAX_KML_BYTES:
            return None
        return z.read(entry).decode("utf-8", errors="ignore")


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0088
    lo1, la1, lo2, la2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def placemark_names(path: Path) -> list[str | None]:
    """The name of every placemark in file order (None where it has none): what verify re-reads a marker against."""
    kml = _kml_text(path)
    if kml is None:
        return []
    return [(n.strip() if (n := _name(body)) is not None else None) for body in _placemarks(kml)]


def parse_kmz_markers(fi: FileInfo) -> list[Fact]:
    kml = _kml_text(fi.path)
    if kml is None:
        return []
    markers: dict[float, tuple[str, tuple[float, float], int]] = {}
    for i, body in enumerate(_placemarks(kml), start=1):
        name = _name(body)
        nm = NAME.match(name) if name is not None else None
        point = _point(body) if nm else None
        if point is None:
            continue
        km = int(nm.group(1)) + int(nm.group(2)) / 1000
        markers.setdefault(km, (name.strip(), point, i))
    if len(markers) < 2:
        return []
    doc = fi.doc_type.value
    out: list[Fact] = []
    keys = []
    for km in sorted(markers):
        raw, _, idx = markers[km]
        src = Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, section=f"KML placemark {idx}",
                     text_snippet=raw)
        key = f"{doc}:KMZ#{raw}"
        keys.append((key, km, src))
        out.append(_fact("kmz_marker", key, "ch_km", raw, km, src, Method.regex, unit="km"))
    worst, worst_pair, ground = -1e9, "", 0.0
    for (ka, a, sa), (kb, b, sb) in zip(keys, keys[1:]):
        chord = _haversine_km(markers[a][1], markers[b][1])
        ground += chord
        excess_m = (chord - (b - a)) * 1000
        raw = f"{markers[a][0]} to {markers[b][0]}: {chord * 1000:.0f} m apart on the ground"
        if excess_m > worst:
            worst, worst_pair = excess_m, raw
        pkey, pin = f"{doc}:KMZ#{markers[a][0]}..{markers[b][0]}", [f"{ka}|ch_km", f"{kb}|ch_km"]
        out += [_fact("kmz_marker_pair", pkey, "from_km", markers[a][0], a, [sa, sb], Method.derived, [pin[0]], "km"),
                _fact("kmz_marker_pair", pkey, "to_km", markers[b][0], b, [sa, sb], Method.derived, [pin[1]], "km"),
                _fact("kmz_marker_pair", pkey, "ground_m", raw, round(chord * 1000, 1), [sa, sb], Method.derived, pin,
                      "m"),
                _fact("kmz_marker_pair", pkey, "excess_m", raw, round(excess_m, 1), [sa, sb], Method.derived, pin,
                      "m")]
    first, last = keys[0], keys[-1]
    inputs = [f"{k}|ch_km" for k, _, _ in keys]
    srcs = [first[2], last[2]]
    skey = f"{doc}:KMZ#summary"
    out += [_fact("kmz_marker_summary", skey, "markers", f"{len(keys)} chainage markers", len(keys), srcs,
                  Method.derived, inputs),
            _fact("kmz_marker_summary", skey, "first_km", markers[first[1]][0], first[1], srcs, Method.derived,
                  [f"{first[0]}|ch_km"], "km"),
            _fact("kmz_marker_summary", skey, "last_km", markers[last[1]][0], last[1], srcs, Method.derived,
                  [f"{last[0]}|ch_km"], "km"),
            _fact("kmz_marker_summary", skey, "ground_km", f"sum of {len(keys) - 1} marker-to-marker distances",
                  round(ground, 3), srcs, Method.derived, inputs, "km"),
            _fact("kmz_marker_summary", skey, "max_excess_m", worst_pair, round(worst, 1), srcs, Method.derived,
                  inputs, "m"),
            _fact("kmz_marker_summary", skey, "worst_pair", worst_pair, worst_pair, srcs, Method.derived, inputs)]
    lkey = f"{doc}:LEN#design@kmz"
    span = round(last[1] - first[1], 3)
    raw = f"{markers[last[1]][0]} - {markers[first[1]][0]}"
    lin = [f"{first[0]}|ch_km", f"{last[0]}|ch_km"]
    out += [_fact("project_length", lkey, "kind", raw, "design", srcs, Method.derived, lin),
            _fact("project_length", lkey, "name", raw, "design length", srcs, Method.derived, lin),
            _fact("project_length", lkey, "length_km", raw, span, srcs, Method.derived, lin, "km")]
    return out
