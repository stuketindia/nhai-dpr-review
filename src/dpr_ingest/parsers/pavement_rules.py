"""IRC:37-2018 requirements that can be read straight from the pavement design report (checklist G14):
- Table 9.1 / cl. 9.1: design traffic over 50 msa -> surface course SMA, GGRB, or BC with MODIFIED bitumen;
- cl. 9.1: 20 msa or more -> DBM with VG40 (or modified) bitumen;
- cl. 7.2.2: a single filter-cum-drainage GSB layer at least 150 mm (checked by a rule on the GSB thicknesses).
Each requirement becomes a derived design_param ('..._gap': 1 when the requirement is not met by what the report
states, 0 when it is), cited to the statements it was read from. 'Not stated' is read as not met, so the rules are
orange: a binder named only in the BOQ or the specifications would be missed here."""
from __future__ import annotations

import re

from ..inventory import FileInfo
from ..models import Fact, Method
from .project_facts import texts
from .summary import _fact

# The surface course: a 'composition for main carriageway comprises of: Bituminous Concrete (BC)' list, or a layer
# table row 'BC Surface course 40'. Tried in that order; a match whose token cannot be boxed on the page is skipped.
SURFACE = [(re.compile(r"composition\s+for\s+main\s+carriageway\s+comprises\s+of\s*:?\s*[•\-]?\s*"
                       r"([A-Za-z][A-Za-z ]{2,40}?)\s*\(([A-Z]{2,5})\)", re.I), lambda m: (f"({m.group(2)})", m.group(2))),
           (re.compile(r"\b([A-Z]{2,5})\s+Surface\s+course\b"), lambda m: (m.group(1), m.group(1)))]
MODIFIED = re.compile(r"\b(?:PMB|CRMB|polymer[\s-]+modified|crumb[\s-]+rubber|modified\s+(?:bitumen|binders?))\b", re.I)
VG40 = re.compile(r"\bVG\s*-?\s*40\b", re.I)


def irc37_requirements(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    doc = fi.doc_type.value
    msa = next((f for f in facts if f.record_type == "design_param" and f.field == "design_traffic_msa"), None)
    if msa is None or not isinstance(msa.value_norm, (int, float)):
        return []
    surface = modified = vg40 = None
    for t in texts(fi):
        for rx, parts in SURFACE if surface is None else []:
            m = rx.search(t.text)
            if m:
                token, code = parts(m)
                src = t.locate(token, "Surface" if "Surface" in m.group(0) else token)
                if src is not None:
                    surface = _fact("design_param", f"{doc}:DP#surface_course", "surface_course", token,
                                    code.upper(), src, Method.regex)
                    break
        if modified is None:
            m = MODIFIED.search(t.text)
            if m:
                src = t.locate(m.group(0), m.group(0))
                if src is not None:
                    modified = _fact("design_param", f"{doc}:DP#modified_binder", "modified_binder", m.group(0),
                                     "yes", src, Method.regex)
        if vg40 is None:
            m = VG40.search(t.text)
            if m:
                src = t.locate(m.group(0), m.group(0))
                if src is not None:
                    vg40 = _fact("design_param", f"{doc}:DP#vg40_binder", "vg40_binder", m.group(0), "yes", src,
                                 Method.regex)
    out = [f for f in (surface, modified, vg40) if f is not None]
    traffic = float(msa.value_norm)
    if surface is not None:
        needs_modified = traffic > 50 and surface.value_norm in ("BC", "SDBC")
        gap = 1 if needs_modified and modified is None else 0
        inputs = [f"{msa.record_key}|{msa.field}", f"{surface.record_key}|surface_course"] + \
                 ([f"{modified.record_key}|modified_binder"] if modified else [])
        out.append(_fact("design_param", f"{doc}:DP#irc37_surface_gap", "irc37_surface_gap",
                         f"{traffic:g} msa, surface {surface.value_norm}, modified binder "
                         f"{'stated' if modified else 'not stated'}", gap,
                         [msa.sources[0], surface.sources[0]], Method.derived, inputs))
    if traffic >= 20:
        gap = 0 if (vg40 or modified) else 1
        inputs = [f"{msa.record_key}|{msa.field}"] + ([f"{vg40.record_key}|vg40_binder"] if vg40 else []) + \
                 ([f"{modified.record_key}|modified_binder"] if modified else [])
        out.append(_fact("design_param", f"{doc}:DP#irc37_dbm_gap", "irc37_dbm_gap",
                         f"{traffic:g} msa, VG40 {'stated' if vg40 else 'not stated'}", gap,
                         [msa.sources[0]] + ([vg40.sources[0]] if vg40 else []), Method.derived, inputs))
    return out
