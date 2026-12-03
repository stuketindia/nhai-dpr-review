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


def _facilities(st: Store, tol: float) -> int:
    """The same facility (kind, and side when both say it) at nearly the same chainage in two documents."""
    rows = st.query("SELECT doc_type, record_key, kind, ch_km, side FROM facilities WHERE typeof(ch_km) IN ('real','integer')")
    n = 0
    for a, b in combinations(rows, 2):
        if a["doc_type"] == b["doc_type"] or a["kind"] != b["kind"]:
            continue
        if a["side"] and b["side"] and a["side"] != b["side"]:
            continue
        d = abs(a["ch_km"] - b["ch_km"])
        if d <= tol:
            st.add_link("facility", a["record_key"], b["record_key"], 1.0, round(d, 4), "chainage_side",
                        "same kind and side within tolerance")
            n += 1
    return n


def _junctions(st: Store, tol: float) -> int:
    """The same junction (type X/T/Y) at nearly the same chainage in two documents; the nearest one wins."""
    rows = st.query("SELECT doc_type, record_key, jtype, ch_km FROM junctions WHERE typeof(ch_km) IN ('real','integer')")
    n = 0
    for a in rows:
        cands = [(abs(a["ch_km"] - b["ch_km"]), b) for b in rows if b["doc_type"] > a["doc_type"]
                 and b["jtype"] == a["jtype"] and abs(a["ch_km"] - b["ch_km"]) <= tol]
        for d, b, why in _best(a, cands):
            st.add_link("junction", a["record_key"], b["record_key"], 1.0, round(d, 4), "chainage_type",
                        why or "same type within tolerance")
            n += 1
    return n


def _design_params(st: Store) -> int:
    """The same declared parameter in two documents (e.g. design life in the Main Report and the Pavement Report)."""
    rows = st.query("SELECT doc_type, record_key, param FROM design_params")
    n = 0
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["param"]].append(r)
    for param, rs in by.items():
        for a, b in combinations(rs, 2):
            if a["doc_type"] != b["doc_type"]:
                st.add_link("design_param", a["record_key"], b["record_key"], 1.0, 0.0, "same_parameter",
                            f"same parameter {param}")
                n += 1
    return n


def _features(st: Store) -> int:
    """The same feature kind (e.g. PUP) counted in two tables: across documents, or twice in one document."""
    rows = st.query("SELECT doc_type, record_key, kind FROM feature_counts WHERE kind IS NOT NULL")
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["kind"]].append(r)
    n = 0
    for kind, rs in by.items():
        for a, b in combinations(rs, 2):
            st.add_link("feature", a["record_key"], b["record_key"], 1.0, 0.0, "same_kind", f"both count {kind}")
            n += 1
    return n


def _cost_lines(st: Store) -> int:
    """The same cost-abstract line (same ref like '(A)' or 'ii', or the same sub-estimate head) in two documents."""
    rows = st.query("SELECT doc_type, record_key, ref, head FROM cost_lines")
    n = 0
    for a, b in combinations(rows, 2):
        if a["doc_type"] == b["doc_type"]:
            continue
        same = (a["ref"] and a["ref"] == b["ref"]) or (a["head"] and a["head"] == b["head"])
        if same:
            st.add_link("cost_line", a["record_key"], b["record_key"], 1.0, 0.0, "same_line",
                        f"same line {a['ref'] or a['head']}")
            n += 1
    return n


def _kind_pairs(st: Store, table: str, link_type: str) -> int:
    """Two records of the same kind (land: private land; length: design length; clearance: forest), in two documents
    or twice in one."""
    by: dict[str, list[dict]] = defaultdict(list)
    for r in st.query(f'SELECT doc_type, record_key, kind FROM "{table}" WHERE kind IS NOT NULL'):
        by[r["kind"]].append(r)
    n = 0
    for kind, rs in by.items():
        for a, b in combinations(rs, 2):
            st.add_link(link_type, a["record_key"], b["record_key"], 1.0, 0.0, "same_kind", f"both give {kind}")
            n += 1
    return n


def _cost_comparisons(st: Store) -> int:
    n = 0
    rows = st.query("SELECT * FROM cost_comparisons")
    for a, b in combinations(rows, 2):
        if a["head"] == b["head"] and a["role"] != b["role"]:
            st.add_link("cost_comparison", a["record_key"], b["record_key"], 1.0, None,
                        "same_head", "supporting total and abstract have the same cost head")
            n += 1
    rows = st.query("SELECT * FROM economic_costs")
    for a, b in combinations(rows, 2):
        if a["doc_type"] != b["doc_type"]:
            st.add_link("economic_cost", a["record_key"], b["record_key"], 1.0, None,
                        "capital_cost", "explicit analysis capital cost and workbook project total")
            n += 1
    return n


def _vdfs(st: Store) -> int:
    """Survey VDF of one class in two reports (vdf_survey); a VDF used in an MSA table and the survey VDF of the same
    class in the same report (vdf_used). Combined classes have no survey counterpart and stay unlinked."""
    rows = st.query("SELECT doc_type, record_key, kind, vclass FROM vdfs")
    n = 0
    for a, b in combinations(rows, 2):
        if a["vclass"] != b["vclass"]:
            continue
        if a["kind"] == b["kind"] == "survey" and a["doc_type"] != b["doc_type"]:
            st.add_link("vdf_survey", a["record_key"], b["record_key"], 1.0, 0.0, "same_class", a["vclass"])
            n += 1
        elif {a["kind"], b["kind"]} == {"survey", "used"} and a["doc_type"] == b["doc_type"]:
            used, survey = (a, b) if a["kind"] == "used" else (b, a)
            st.add_link("vdf_used", used["record_key"], survey["record_key"], 1.0, 0.0, "same_class", a["vclass"])
            n += 1
    return n


def _env_lengths(st: Store) -> int:
    """The same protected area on the same basis (existing highway / project length), in two places."""
    rows = st.query("SELECT doc_type, record_key, kind, basis FROM env_lengths")
    n = 0
    for a, b in combinations(rows, 2):
        if a["kind"] == b["kind"] and a["basis"] == b["basis"]:
            st.add_link("env_length", a["record_key"], b["record_key"], 1.0, 0.0, "same_area_and_basis",
                        f"{a['kind']} / {a['basis']}")
            n += 1
    return n


def link_all(store: Store, tol_km: float = 0.050) -> int:
    store.db.execute("DELETE FROM links")
    n = (_structures(store, tol_km) + _tcs(store) + _curves(store, tol_km) + _design_params(store)
         + _cost_comparisons(store) + _facilities(store, tol_km) + _junctions(store, tol_km) + _features(store) + _cost_lines(store)
         + _kind_pairs(store, "land_areas", "land") + _kind_pairs(store, "project_lengths", "length")
         + _kind_pairs(store, "clearances", "clearance") + _vdfs(store) + _env_lengths(store)
         + _kind_pairs(store, "sign_counts", "sign_count"))
    limits = store.query("SELECT record_key FROM project_limits")
    for a, b in combinations(limits, 2):
        store.add_link("project_limits", a["record_key"], b["record_key"], 1.0, None,
                       "stated_design_range", "both state the project design chainage range")
        n += 1
    store.commit()
    return n
