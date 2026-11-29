"""Match mentions of the same thing across documents. Writes only to `links`; never edits facts.

A link says "these two mentions are probably the same structure/segment/curve" plus how far apart
they are, so part 2 can compare their values. Differences are left exactly as found."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from .store import Store

LINKABLE = ("design", "unknown", None)
CULVERTS = {"CULVERT", "BOX_CULVERT", "PIPE_CULVERT", "SLAB_CULVERT"}


def _same_kind(a: str, b: str) -> bool:
    """Same structure type; a culvert of unstated type ('CULVERT') may match any specific culvert type."""
    return a == b or ({a, b} <= CULVERTS and "CULVERT" in (a, b))


def _by_doc(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        out[r["doc_type"]].append(r)
    return out


def _best(a: dict, cands: list[tuple[float, dict]]) -> list[tuple[float, dict, str]]:
    """Lowest-distance candidate(s); ties are all kept and marked ambiguous."""
    if not cands:
        return []
    cands.sort(key=lambda x: x[0])
    top = [c for c in cands if abs(c[0] - cands[0][0]) < 1e-9]
    reason = "ambiguous" if len(top) > 1 else ""
    return [(d, b, reason) for d, b in top]


def _structures(st: Store, tol: float) -> int:
    rows = st.query("SELECT doc_type, record_key, type, ch_km, chainage_system FROM structures "
                    "WHERE typeof(ch_km) IN ('real','integer')")
    skipped = [r for r in rows if r["chainage_system"] not in LINKABLE]
    if skipped:
        st.log("link", "skipped", f"{len(skipped)} structures with existing chainages are not linked by distance")
    docs = _by_doc([r for r in rows if r["chainage_system"] in LINKABLE])
    n = 0
    for da, db in combinations(sorted(docs), 2):
        for a in docs[da]:
            cands = [(abs(a["ch_km"] - b["ch_km"]), b) for b in docs[db]
                     if _same_kind(a["type"], b["type"]) and abs(a["ch_km"] - b["ch_km"]) <= tol + 1e-9]
            for d, b, why in _best(a, cands):
                how = "type+chainage" if a["type"] == b["type"] else "generic culvert type+chainage"
                st.add_link("structure", a["record_key"], b["record_key"], round(1 - d / tol, 4), round(d, 4),
                            how, why or how)
                n += 1
    return n


def _tcs(st: Store) -> int:
    rows = st.query("SELECT doc_type, record_key, from_km, to_km FROM tcs_segments "
                    "WHERE typeof(from_km) IN ('real','integer') AND typeof(to_km) IN ('real','integer')")
    docs = _by_doc(rows)
    n = 0
    for da, db in combinations(sorted(docs), 2):
        for a in docs[da]:
            cands = []
            for b in docs[db]:
                ov = min(a["to_km"], b["to_km"]) - max(a["from_km"], b["from_km"])
                shorter = min(a["to_km"] - a["from_km"], b["to_km"] - b["from_km"])
                if shorter > 0 and ov / shorter >= 0.5:
                    cands.append((1 - ov / shorter, b))
            for d, b, why in _best(a, cands):
                st.add_link("tcs_segment", a["record_key"], b["record_key"], round(1 - d, 4), None,
                            "chainage_overlap", why or "overlap>=50%")
                n += 1
    return n


def _curves(st: Store, tol: float) -> int:
    rows = st.query("SELECT doc_type, record_key, hip_km, start_km, end_km FROM h_curves")
    num = lambda v: isinstance(v, (int, float))
    spans = [r for r in rows if num(r["start_km"]) and num(r["end_km"])]
    hips = [r for r in rows if num(r["hip_km"])]
    n = 0
    for h in hips:
        cands = [(abs(h["hip_km"] - (s["start_km"] + s["end_km"]) / 2), s) for s in spans
                 if s["doc_type"] != h["doc_type"] and s["start_km"] - tol <= h["hip_km"] <= s["end_km"] + tol]
        for d, s, why in _best(h, cands):
            st.add_link("h_curve", h["record_key"], s["record_key"], 1.0, round(d, 4), "hip_within_curve",
                        why or "hip inside start..end")
            n += 1
    return n


def link_all(store: Store, tol_km: float = 0.050) -> int:
    store.db.execute("DELETE FROM links")
    n = _structures(store, tol_km) + _tcs(store) + _curves(store, tol_km)
    store.commit()
    return n
