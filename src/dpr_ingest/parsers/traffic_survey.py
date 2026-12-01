"""Traffic surveys and pavement design inputs: classified count stations (stated ADT and its daily counts), the axle
load survey, VDF from the survey and VDF used in the MSA tables, base-year traffic, projection span, the basis of the
design CBR. Spec: docs/superpowers/specs/2026-12-02-traffic-pavement-design.md

Values are read from page text and tables and cited to the box of the number (PDF) or the cell (deck)."""
from __future__ import annotations

import re

from ..inventory import FileInfo
from ..models import Fact, Method, Source
from .project_facts import texts
from .summary import _fact, _unique, table_rows

CH = re.compile(r"\bch(?:ainage)?\.?\s*(\d{1,3})\s*\+\s*(\d{3})", re.I)
ADT = re.compile(r"\bADT\s+(?:is|=|:)\s*([\d,]+)\s*veh", re.I)
# a 24-hour row: two dates, '24 hrs', then counts; a count may not run on into the next row's date ('08-03-2026')
DAY_ROW = re.compile(r"(\d{2}-\d{2}-\d{4})\s+(\d{2}-\d{2}-\d{4})\s+24\s*hrs?\.?((?:\s+\d+(?![\d-]))+)")


def _int(raw: str) -> int:
    return int(raw.replace(",", ""))


def _derived(rtype, key, fld, raw, value, srcs, inputs, unit=None) -> Fact:
    return _fact(rtype, key, fld, raw, value, srcs[:6], Method.derived, inputs, unit)


# ---------------------------------------------------------------- classified count stations

def parse_traffic_stations(fi: FileInfo) -> list[Fact]:
    """Per count station (keyed by its chainage): the ADT the report states, and its 24-hour totals. A statement or a
    row belongs to the station whose chainage was last mentioned before it in the report."""
    doc = fi.doc_type.value
    stations: dict[str, dict] = {}
    current = None
    for t in texts(fi):
        events = [(m.start(), "ch", m) for m in CH.finditer(t.text)] + \
                 [(m.start(), "adt", m) for m in ADT.finditer(t.text)] + \
                 [(m.start(), "day", m) for m in DAY_ROW.finditer(t.text)]
        for _, kind, m in sorted(events, key=lambda e: e[0]):
            if kind == "ch":
                raw = f"{m.group(1)}+{m.group(2)}"
                current = raw
                stations.setdefault(raw, {"ch": None, "adt": None, "days": {}})
                if stations[raw]["ch"] is None:
                    stations[raw]["ch"] = (raw, t.locate(raw, raw))
            elif current is None:
                continue
            elif kind == "adt" and stations[current]["adt"] is None:
                stations[current]["adt"] = (m.group(1), t.locate(m.group(1), "ADT"))
            elif kind == "day":
                total = m.group(3).split()[-1]
                start = m.group(1)
                if start not in stations[current]["days"]:
                    stations[current]["days"][start] = (total, t.locate(total, start))
    out: list[Fact] = []
    seen: dict = {}
    for ch, s in stations.items():
        if s["ch"] is None or s["ch"][1] is None or (s["adt"] is None and not s["days"]):
            continue
        key = _unique(seen, f"{doc}:STN#{ch}")
        a, b = ch.split("+")
        out.append(_fact("traffic_station", key, "chainage_km", ch, int(a) + int(b) / 1000, s["ch"][1], Method.regex,
                         unit="km"))
        if s["adt"] and s["adt"][1] is not None:
            out.append(_fact("traffic_station", key, "adt_stated", s["adt"][0], _int(s["adt"][0]), s["adt"][1],
                             Method.regex, unit="veh/day"))
        days = [(d, raw, src) for d, (raw, src) in s["days"].items() if src is not None]
        if days:
            for i, (d, raw, src) in enumerate(days, start=1):
                out.append(_fact("traffic_station", key, f"day_total_{i}", raw, _int(raw), src, Method.regex,
                                 unit="veh"))
            inputs = [f"{key}|day_total_{i}" for i in range(1, len(days) + 1)]
            srcs = [src for _, _, src in days]
            mean = sum(_int(raw) for _, raw, _ in days) / len(days)
            out.append(_derived("traffic_station", key, "days", f"{len(days)} daily totals", len(days), srcs, inputs))
            out.append(_derived("traffic_station", key, "adt_mean", f"mean of {len(days)} daily totals",
                                round(mean, 4), srcs, inputs, "veh/day"))
            if s["adt"] and s["adt"][1] is not None:
                out.append(_derived("traffic_station", key, "adt_diff", f"|{s['adt'][0]} - {mean:.1f}|",
                                    round(abs(_int(s["adt"][0]) - mean), 4), [s["adt"][1]] + srcs,
                                    [f"{key}|adt_stated", f"{key}|adt_mean"], "veh/day"))
    return out


# the duration is often in the sentence after the one naming the survey: allow 300 characters, across one full stop
AXLE_HOURS = re.compile(r"axle\s+load\s+survey(?:[^.]|\.(?=\s+The\b)){0,300}?over\s+a\s+(\d+)[\s-]*hours?\s+period",
                        re.I)
AXLE_DAYS = re.compile(r"axle\s+load\s+survey(?:[^.]|\.(?=\s+The\b)){0,300}?for\s+(\d+)\s+"
                       r"(?:normal\s+|continuous\s+)?days", re.I)


def survey_summary(fi: FileInfo, station_facts: list[Fact]) -> list[Fact]:
    """How many count stations and days, and how many axle load stations and days, the report gives."""
    doc = fi.doc_type.value
    key = f"{doc}:SURVEY"
    out: list[Fact] = []
    days = [f for f in station_facts if f.record_type == "traffic_station" and f.field == "days"]
    if days:
        srcs = [f.sources[0] for f in days]
        inputs = [f"{f.record_key}|days" for f in days]
        out.append(_derived("traffic_survey_summary", key, "tvc_stations", f"{len(days)} stations with daily counts",
                            len(days), srcs, inputs))
        out.append(_derived("traffic_survey_summary", key, "tvc_days_min", "fewest days at a station",
                            min(f.value_norm for f in days), srcs, inputs))
    vdf = [f for f in parse_vdf_survey(fi) if f.field == "location"]
    if vdf:
        locs = {f.value_norm for f in vdf}
        first = {f.value_norm: f for f in vdf}
        out.append(_derived("traffic_survey_summary", key, "axle_stations", f"{len(locs)} location(s) in the VDF table",
                            len(locs), [f.sources[0] for f in first.values()],
                            [f"{f.record_key}|location" for f in first.values()]))
    for t in texts(fi):
        m = AXLE_DAYS.search(t.text)
        if m:
            src = t.locate(m.group(1), "xle load")
            if src is not None:
                out.append(_fact("traffic_survey_summary", key, "axle_days", m.group(1), int(m.group(1)), src,
                                 Method.regex, unit="days"))
                break
        m = AXLE_HOURS.search(t.text)
        if m:
            src = t.locate(m.group(1), "hour")
            if src is not None:
                hours = int(m.group(1))
                out.append(_fact("traffic_survey_summary", key, "axle_days", m.group(1), max(1, round(hours / 24)),
                                 src, Method.regex, unit="days"))
                break
    return out


# ---------------------------------------------------------------- VDF

CLASS_RX = [
    ("combined", r"BUS\s*/\s*2[\s-]*Axle(?:\s*Truck)?\s*/\s*3[\s-]*Axle(?:\s*Truck)?"),
    ("lcv", r"\bLCV\b"),
    ("mav", r"Multi[\s-]*Axle(?:\s*Truck)?|\bMAV\b"),
    ("tractor_trailer", r"Tractor\s+with\s+Trail(?:e|o)r|Truck[\s-]*trailer"),
    ("tractor", r"Tractor\s+without\s+Trail(?:e|o)r"),
    ("bus", r"\bBus(?:es)?\b"),
    ("two_axle", r"\b2[\s-]*Axle(?:\s*Truck)?"),
    ("three_axle", r"\b3[\s-]*Axle(?:\s*Truck)?"),
]
CLASS_NAMES = {"combined": "Bus / 2-axle / 3-axle trucks (combined)", "lcv": "LCV", "mav": "multi-axle trucks",
               "tractor_trailer": "tractor with trailer", "tractor": "tractor without trailer", "bus": "buses",
               "two_axle": "2-axle trucks", "three_axle": "3-axle trucks"}
_ANY_CLASS = re.compile("|".join(f"(?P<{k}>{rx})" for k, rx in CLASS_RX), re.I)


def classes_in(text: str) -> list[str]:
    """Vehicle classes named in a table header, in order, stopping when one repeats (headers often list them twice)."""
    out = []
    for m in _ANY_CLASS.finditer(text):
        k = m.lastgroup
        if k in out:
            break
        out.append(k)
    return out


VDF_SURVEY = re.compile(r"Damage\s+Factors?[^.]{0,200}?Location\s+(?:Direction\s+)?"
                        r"((?:(?:LCV|Bus(?:es)?|2[\s-]*Axle|3[\s-]*Axle|Multi[\s-]*Axle|MAV)\s+){2,8})"
                        r"(.{1,40}?)\s((?:\d+\.\d+\s+){1,7}\d+\.\d+)", re.I)


def _vdf_facts(doc: str, kind: str, loc: str, pairs, seen) -> list[Fact]:
    out = []
    for vclass, raw, src in pairs:
        key = _unique(seen, f"{doc}:VDF{'S' if kind == 'survey' else 'U'}#{vclass}@{loc}")
        out.append(_fact("vdf", key, "kind", raw, kind, src, Method.regex))
        out.append(_fact("vdf", key, "vclass", raw, vclass, src, Method.regex))
        out.append(_fact("vdf", key, "name", raw, CLASS_NAMES[vclass], src, Method.regex))
        out.append(_fact("vdf", key, "location", raw, loc, src, Method.regex))
        out.append(_fact("vdf", key, "vdf", raw, float(raw), src, Method.regex))
    return out


def parse_vdf_survey(fi: FileInfo) -> list[Fact]:
    """VDF per vehicle class from the axle load survey's VDF table: class names in the header, then a location and the
    numbers in the same order."""
    out: list[Fact] = []
    seen: dict = {}
    for t in texts(fi):
        for m in VDF_SURVEY.finditer(t.text):
            cls = classes_in(m.group(1))
            nums = m.group(3).split()[:len(cls)]  # the row may run on into the next section number ('7.3 …')
            if len(cls) != len(nums):
                continue
            loc = " ".join(m.group(2).split())
            pairs = [(c, n, t.locate(n, "Damage Factor")) for c, n in zip(cls, nums)]
            if any(src is None for _, _, src in pairs):
                continue
            out += _vdf_facts(fi.doc_type.value, "survey", loc, pairs, seen)
    return out


VDF_USED = re.compile(r"Location\s*:?\s*(.{1,60}?)\s+VDF\s+((?:\d+(?:\.\d+)?\s+){1,9})LDF", re.I)


def parse_vdf_used(fi: FileInfo) -> list[Fact]:
    """VDF per class used in the MSA tables: the numbers after 'VDF', paired in order with the classes the table's
    header names. Tables whose class count differs from the VDF count are skipped."""
    out: list[Fact] = []
    seen: dict = {}
    done: set[str] = set()
    for t in texts(fi):
        for m in VDF_USED.finditer(t.text):
            loc = " ".join(m.group(1).split())
            if loc in done:
                continue
            nums = m.group(2).split()
            header = t.text[m.end(): m.end() + 600]
            h = re.search(r"Cumulative\s+MSA\s+(.*)", header, re.I)
            cls = classes_in(h.group(1) if h else header)
            if len(cls) != len(nums):
                continue
            pairs = [(c, n, t.locate(n, "VDF")) for c, n in zip(cls, nums)]
            if any(src is None for _, _, src in pairs):
                continue
            done.add(loc)
            out += _vdf_facts(fi.doc_type.value, "used", loc, pairs, seen)
    return out


# ---------------------------------------------------------------- base-year traffic

MR_PCU = re.compile(r"traffic\s+volume[^.]{0,80}?\bis\s+([\d,]{4,9})\s*PCUs?\b", re.I)


def parse_base_traffic(fi: FileInfo) -> list[Fact]:
    """Base-year traffic per section: tables with 'Veh/Day' and 'PCU/Day' columns and a 'Total' row (one pair of
    columns per section, the section named in the row above); and 'traffic volume … is N PCU/day' sentences."""
    doc = fi.doc_type.value
    out: list[Fact] = []
    seen: dict = {}
    for tid, page, rows in table_rows(fi):
        hi = next((i for i, r in enumerate(rows) if any(re.fullmatch(r"veh\s*/\s*day", c.text, re.I) for c in r)
                   and any(re.fullmatch(r"pcus?\s*/\s*day", c.text, re.I) for c in r)), None)
        total = next((r for r in rows if r and re.match(r"total", r[0].text, re.I)), None)
        if hi is None or total is None:
            continue
        veh_cols = [c.src.col for c in rows[hi] if re.fullmatch(r"veh\s*/\s*day", c.text, re.I)]
        pcu_cols = [c.src.col for c in rows[hi] if re.fullmatch(r"pcus?\s*/\s*day", c.text, re.I)]
        above = rows[hi - 1] if hi > 0 else []
        for vc in veh_cols:
            pc = next((p for p in pcu_cols if p > vc), None)
            vcell = next((c for c in total if c.src.col == vc), None)
            pcell = next((c for c in total if c.src.col == pc), None) if pc is not None else None
            if vcell is None or not re.fullmatch(r"[\d,]+", vcell.text):
                continue
            sec = next((c for c in sorted(above, key=lambda c: -(c.src.col or 0)) if (c.src.col or 0) <= vc), None)
            label = sec.text if sec else f"column {vc}"
            key = _unique(seen, f"{doc}:BASE#{tid}.{vc}")
            out.append(_fact("base_traffic", key, "section", label, label, sec.src if sec else vcell.src))
            out.append(_fact("base_traffic", key, "veh_day", vcell.text, _int(vcell.text), vcell.src, unit="veh/day"))
            if pcell is not None and re.fullmatch(r"[\d,]+", pcell.text):
                out.append(_fact("base_traffic", key, "pcu_day", pcell.text, _int(pcell.text), pcell.src,
                                 unit="PCU/day"))
    if fi.path.suffix.lower() == ".pdf":
        for t in texts(fi):
            for m in MR_PCU.finditer(t.text):
                src = t.locate(m.group(1), "PCU")
                if src is None:
                    continue
                key = _unique(seen, f"{doc}:BASE#{t.group}")
                out.append(_fact("base_traffic", key, "section", m.group(1), "highway (stated in text)", src,
                                 Method.regex))
                out.append(_fact("base_traffic", key, "pcu_day", m.group(1), _int(m.group(1)), src, Method.regex,
                                 unit="PCU/day"))
    return out


# ---------------------------------------------------------------- projection span

def projection_span(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """How many years ahead traffic is projected: PCU projection (last year - first year) and MSA tables (last year -
    opening year, the design period counted from opening)."""
    doc = fi.doc_type.value
    out: list[Fact] = []
    for table, rtype in (("pcu", "pcu_year"), ("msa", "msa_year")):
        years = [f for f in facts if f.record_type == rtype and f.field == "year" and isinstance(f.value_norm, int)]
        if not years:
            continue
        first = min(years, key=lambda f: f.value_norm)
        last = max(years, key=lambda f: f.value_norm)
        start = first
        if table == "msa":
            opening = [f for f in facts if f.record_type == "msa_param" and f.field == "opening_year"]
            if not opening:
                continue
            start = opening[0]
        key = f"{doc}:SPAN#{table}"
        out.append(_derived("projection_span", key, "table", table, table, [start.sources[0]],
                            [f"{start.record_key}|{start.field}"]))
        out.append(_derived("projection_span", key, "first_year", str(start.value_norm), start.value_norm,
                            [start.sources[0]], [f"{start.record_key}|{start.field}"]))
        out.append(_derived("projection_span", key, "last_year", str(last.value_norm), last.value_norm,
                            [last.sources[0]], [f"{last.record_key}|{last.field}"]))
        out.append(_derived("projection_span", key, "span_years", f"{last.value_norm} - {start.value_norm}",
                            last.value_norm - start.value_norm, [start.sources[0], last.sources[0]],
                            [f"{start.record_key}|{start.field}", f"{last.record_key}|{last.field}"]))
    return out


# ---------------------------------------------------------------- basis of the design CBR

SUBGRADE_TOP = re.compile(r"CBR\s+of\s+(\d+(?:\.\d+)?)\s*%[^.]{0,80}?\btop\s+of\s+(?:the\s+)?(?:completed\s+)?subgrade",
                          re.I)


def cbr_basis(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """The CBR a design may assume: the 90th-percentile test CBR, or a higher CBR the report requires at the top of a
    built (borrow) subgrade. cbr_basis_excess = design CBR - the larger of the two (<= 0 is consistent)."""
    doc = fi.doc_type.value
    out: list[Fact] = []
    top = None
    for t in texts(fi):
        m = SUBGRADE_TOP.search(t.text)
        if m:
            src = t.locate(m.group(1), "top of")
            if src is not None:
                top = _fact("design_param", f"{doc}:DP#subgrade_top_cbr_pct", "subgrade_top_cbr_pct", m.group(1),
                            float(m.group(1)), src, Method.regex, unit="%")
                out.append(top)
                break
    def get(field):
        return next((f for f in facts if f.record_type == "design_param" and f.field == field), None)
    design = get("design_cbr_pct")
    tested = get("p90_cbr_computed") or get("p90_cbr_reported")
    if design is None or (tested is None and top is None):
        return out
    bases = [b for b in (tested, top) if b is not None]
    allowed = max(float(b.value_norm) for b in bases)
    out.append(_derived("design_param", f"{doc}:DP#cbr_basis_excess", "cbr_basis_excess",
                        f"{design.value_norm} - max({', '.join(str(b.value_norm) for b in bases)})",
                        round(float(design.value_norm) - allowed, 4), [design.sources[0]] + [b.sources[0] for b in bases],
                        [f"{design.record_key}|{design.field}"] + [f"{b.record_key}|{b.field}" for b in bases], "%"))
    return out
