"""What did each rule actually check? Every enabled rule reports an outcome on every run, so nothing is silently
skipped — on this DPR or any other.

  status      passed | issues | nothing_to_check | not_checked
  confidence  green  = every item the rule applies to was checked (or the rule plainly does not apply here)
              orange = checked partly (some items unreadable / unclassifiable), or no item matched and a person
                       should confirm there really are none
              red    = could not check: the data was not found. The reason says whether the document is not in
                       the package or is present but nothing usable was read from it (layout not recognised).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..store import Store
from .checks import (LINK_TABLE, _cond_ok, _num, _rows, declared_rows, declared_value, match_docs,
                     param_names, required_item_data, templated)
from .model import CheckType, Condition, Rule

DOC_LABEL = {
    "schedule_a": "Schedule A", "schedule_b": "Schedule B", "schedule_c": "Schedule C", "schedule_d": "Schedule D",
    "main_report": "Main Report", "pavement_report": "Pavement Design Report",
    "traffic_report": "Traffic Survey Report", "tcs_drawing": "TCS drawings", "tcs_schedule": "TCS schedule",
    "plan_profile": "Plan & Profile drawings", "road_furniture": "Road Furniture drawings",
    "curve_report": "Curve report", "cost_estimate": "Cost estimate", "presentation": "Presentation",
    "alignment": "Alignment (KMZ)", "unknown": "Unclassified files",
    "drainage_report": "Drainage Design Report", "engineering_report": "Engineering Report",
    "geotech_report": "Sub-soil exploration appendix", "field_data_volume": "Field and design input data appendix",
}
# which documents feed each flat table (what part 1 parses today)
TABLE_DOCS = {
    "cost_comparisons": ["cost_estimate"], "cost_subestimates": ["cost_estimate"],
    "normative_costs": ["cost_estimate", "presentation"], "escalation_summaries": ["main_report", "presentation", "cost_estimate"],
    "escalation_statements": ["main_report", "presentation", "cost_estimate"], "material_quantities": ["cost_estimate"],
    "economic_costs": ["main_report", "cost_estimate"],
    "report_items": ["main_report", "plan_profile", "tcs_drawing", "road_furniture", "unknown"],
    "project_limits": ["main_report", "schedule_a", "schedule_b", "schedule_c", "schedule_d", "presentation"],
    "existing_row_lengths": ["main_report"], "drawing_sheets": ["plan_profile"],
    "structures": ["schedule_a", "schedule_b", "plan_profile"],
    "tcs_segments": ["tcs_schedule", "cost_estimate"],
    "h_curves": ["curve_report", "plan_profile", "road_furniture"],
    "v_curves": ["curve_report", "plan_profile"],
    "listed_sections": ["schedule_a", "schedule_b", "schedule_c", "schedule_d", "plan_profile"],
    "facilities": ["schedule_c", "road_furniture"],
    "boq_items": ["cost_estimate"], "cost_summary": ["cost_estimate"], "qty_traces": ["cost_estimate"],
    "design_params": ["pavement_report", "main_report"], "deviations": ["schedule_d"],
    "msa_years": ["traffic_report", "pavement_report"], "msa_params": ["traffic_report", "pavement_report"],
    "pcu_years": ["traffic_report"],
    "code_citations": ["main_report", "pavement_report", "traffic_report"],
    "tcs_layers": ["tcs_drawing"], "layer_measures": ["cost_estimate"],
    "junctions": ["schedule_b", "main_report"], "junction_counts": ["main_report"],
    "feature_counts": ["main_report", "presentation", "schedule_b", "plan_profile", "schedule_c", "road_furniture",
                       "cost_estimate"],
    "cost_lines": ["main_report", "presentation", "cost_estimate"], "env_lengths": ["main_report", "presentation"],
    "land_areas": ["main_report", "presentation", "cost_estimate"],
    "sign_counts": ["road_furniture", "cost_estimate"],
    "project_lengths": ["main_report", "presentation", "cost_estimate"], "cost_list_items": ["cost_estimate"],
    "land_totals": ["main_report", "presentation"],
    "toll_gaps": ["main_report", "presentation"], "clearances": ["main_report", "presentation"],
    "traffic_stations": ["traffic_report"], "traffic_survey_summaries": ["traffic_report"],
    "vdfs": ["traffic_report", "pavement_report"], "base_traffic": ["presentation", "main_report"],
    "projection_spans": ["traffic_report", "pavement_report"],
    "table_totals": ["schedule_a", "schedule_b", "schedule_c", "schedule_d", "tcs_schedule", "main_report", "presentation"],
    "widening_refs": ["curve_report"], "tcs_sections": ["tcs_drawing"],
    "kmz_marker_summaries": ["alignment"], "kmz_marker_pairs": ["alignment"],
    "railway_crossings": ["main_report", "presentation", "traffic_report"],
}
NOUN = {
    "cost_comparisons": "supporting cost totals", "cost_subestimates": "supporting estimates",
    "normative_costs": "normative percentage statements", "escalation_summaries": "escalation summaries",
    "material_quantities": "material quantities", "economic_costs": "explicit capital costs",
    "report_items": "required items", "project_limits": "stated design chainage ranges",
    "existing_row_lengths": "ROW length summaries", "drawing_sheets": "drawing sheets",
    "structures": "structures", "tcs_segments": "TCS segments", "h_curves": "horizontal curves",
    "v_curves": "vertical curves", "listed_sections": "listed sections", "boq_items": "BOQ lines",
    "cost_summary": "cost summary lines", "qty_traces": "BOQ quantities", "design_params": "design parameters",
    "deviations": "deviation rows", "table_totals": "printed totals", "widening_refs": "widening table rows",
    "tcs_sections": "TCS drawings", "facilities": "facilities", "msa_years": "MSA table years",
    "msa_params": "MSA tables", "pcu_years": "PCU projection years", "code_citations": "code citations",
    "tcs_layers": "layer labels", "layer_measures": "measured layer lines", "junctions": "junctions",
    "junction_counts": "junction counts", "feature_counts": "feature counts", "cost_lines": "cost abstract lines",
    "traffic_stations": "count stations", "traffic_survey_summaries": "survey summaries", "vdfs": "VDF values",
    "base_traffic": "base-year traffic figures", "projection_spans": "traffic projections",
    "env_lengths": "protected-area lengths",
    "land_areas": "land figures", "sign_counts": "sign counts", "project_lengths": "project lengths", "toll_gaps": "toll plaza spacings",
    "clearances": "clearances", "kmz_marker_summaries": "KMZ chainage marker sets",
    "kmz_marker_pairs": "consecutive KMZ chainage markers",
    "railway_crossings": "railway crossing statements",
    "cost_list_items": "structure and junction list rows", "land_totals": "land tables with a total",
}


# plain words for fields, used when a value was not available ("had no <words>")
FIELD_WORDS = {
    "rate_pct": "stated rate", "base": "stated computation base", "amount_cr": "stated cost in crore",
    "outside_pct": "adopted percentage and stated range", "distinct_rates": "readable escalation rate statements",
    "scale_h": "readable horizontal profile scale", "scale_v": "readable vertical profile scale",
    "plan_scale": "readable horizontal plan scale",
    "paper_size": "recognisable paper size", "span_km": "stated start and end sheet chainages",
    "difference_km": "ROW-band lengths and existing length to compare",
    "sum_diff": "SUM total to check (the measurement total is not a plain SUM of its lines)",
    "lines_sum": "SUM total to check (the measurement total is not a plain SUM of its lines)",
    "qty_diff": "measurement-sheet quantity to compare with (typed in, or the reference could not be followed)",
    "in_item_block": "item header in the measurement sheet to compare with",
    "e_pct": "superelevation", "clearance_m": "vertical clearance", "radius_m": "radius",
    "gap_to_next_m": "following section to measure a gap to", "length_diff_m": "length to compare",
    "total_span_m": "span", "k_value": "K value", "grade_in": "gradient", "grade_out": "gradient",
    "design_speed_kmph": "design speed", "adopted_m": "adopted widening", "diff": "computed sum",
    "paved_shoulder_mm": "paved shoulder width", "carriageway_mm": "carriageway width",
    "msa_excess": "class MSA values to recompute",
    "design_speed_min_kmph": "minimum design speed", "design_speed_max_kmph": "maximum design speed", "cum_diff": "cumulative MSA (construction years)",
    "growth_min_pct": "growth rate (too few years or vehicles)",
    ("pcu_years", "sum_diff"): "class PCUs to add up",
    ("clearances", "length_km"): "project length stated in the clearance row",
    ("traffic_stations", "adt_diff"): "stated ADT and daily counts to compare",
    ("traffic_stations", "days"): "daily counts",
    ("traffic_survey_summaries", "axle_days"): "stated axle load survey duration",
    ("traffic_survey_summaries", "axle_stations"): "VDF table with survey locations",
    ("traffic_stations", "adt_mean"): "survey station daily counts",
    ("toll_gaps", "gap_km"): "distance to the neighbouring toll plaza",
    ("cost_lines", "excess_cr"): "computation the tool can redo (per-annum rates depend on an unstated construction period; other lines give no bracketed base such as '(A)')",
}


def words(f: str, table: str | None = None) -> str:
    """Plain words for a field; a table-specific wording wins (the same field name means different things)."""
    return FIELD_WORDS.get((table, f)) or FIELD_WORDS.get(f, f.replace("_", " "))


@dataclass
class Count:
    docs: list[str]                 # where the data comes from
    pool: int = 0                   # items read from those documents (before the rule's conditions)
    applicable: int = 0             # items the rule applies to
    checked: int = 0
    skipped: int = 0
    skip_notes: dict[str, int] = field(default_factory=dict)
    missing: str = ""               # why nothing could be checked (overrides the generic wording)
    not_applicable: str = ""        # project setting says the rule does not apply
    conds: str = ""

    def skip(self, why: str) -> None:
        self.skipped += 1
        self.skip_notes[why] = self.skip_notes.get(why, 0) + 1


def label(doc: str) -> str:
    return DOC_LABEL.get(doc, doc.replace("_", " "))


def doc_status(st: Store, docs: list[str]) -> str:
    """Per source document: not in the package / read, but none of this kind / present, but nothing read at all."""
    parts = []
    for d in dict.fromkeys(docs):
        names = [r["name"] for r in st.query("SELECT name FROM files WHERE doc_type=? ORDER BY name", (d,))]
        n = st.query("SELECT COUNT(*) n FROM facts WHERE doc_type=? AND superseded_by IS NULL", (d,))[0]["n"]
        shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        if not names and not n:
            parts.append(f"{label(d)}: not in the package")
        elif n:
            parts.append(f"{label(d)}: read ({n} values{' from ' + shown if shown else ''}), but none of the kind "
                         "this check needs were found in it")
        else:
            parts.append(f"{label(d)}: present ({shown}) but nothing was read from it (layout not recognised)")
    return "; ".join(parts)


def _tally(st: Store, cnt: Count, results: dict[str, str | None]) -> None:
    """results: record_key -> None (checked) or why it was not. Copies of one object joined by a part 1 link
    (the same curve in the curve report and on the drawing) count once: checked if any copy was checked."""
    parent: dict[str, str] = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for lk in st.query("SELECT key_a, key_b FROM links"):
        if lk["key_a"] in results and lk["key_b"] in results:
            parent[find(lk["key_a"])] = find(lk["key_b"])
    groups: dict[str, list[str | None]] = {}
    for k, why in results.items():
        groups.setdefault(find(k), []).append(why)
    for whys in groups.values():
        if any(w is None for w in whys):
            cnt.checked += 1
        else:
            cnt.skip(whys[0])


def _conds_text(conds) -> str:
    def v(x):
        return ", ".join(map(str, x)) if isinstance(x, (list, tuple)) else str(x)
    return "; ".join(f"{words(c['field']) if c['field'] != 'doc_type' else 'document'} {c['op']} {v(c['value'])}"
                     for c in conds or [])


def _classify(row: dict, conds, settings) -> str:
    """'in' (rule applies), 'out' (a known value excludes it) or 'unknown' (a condition field is missing)."""
    from .checks import _OPS
    unknown = False
    for c in conds or []:
        c = Condition.model_validate(c)
        left = settings.get(c.field[8:]) if c.field.startswith("setting.") else row.get(c.field)
        if left is None:
            unknown = True
            continue
        try:
            if not _OPS[c.op](left, c.value):
                return "out"
        except TypeError:
            unknown = True
    return "unknown" if unknown else "in"


def _setting_block(conds, settings) -> str:
    """If a project-setting condition fails, the rule does not apply to this project at all."""
    from .checks import _OPS
    for c in conds or []:
        c = Condition.model_validate(c)
        if c.field.startswith("setting."):
            v = settings.get(c.field[8:])
            try:
                ok = v is not None and _OPS[c.op](v, c.value)
            except TypeError:
                ok = False
            if not ok:
                return f"applies only when {c.field[8:]} {c.op} {c.value}; this project has {c.field[8:]} = {v}"
    return ""


def _source_docs(table: str, conds) -> list[str]:
    for c in conds or []:
        if c.get("field") == "doc_type" and c.get("op") in ("=", "in"):
            v = c.get("value")
            return list(v) if isinstance(v, list) else [v]
    return TABLE_DOCS.get(table, [])


def _table_pool(st, table, conds, settings) -> tuple[Count, list[dict]]:
    docs = _source_docs(table, conds)
    rows = [r for r in _rows(st, table) if not docs or r["doc_type"] in docs]
    cnt = Count(docs=docs, pool=len(rows), conds=_conds_text([c for c in conds or []
                                                              if not c["field"].startswith("setting.")]))
    cnt.not_applicable = _setting_block(conds, settings)
    applicable = []
    for r in rows:
        k = _classify(r, conds, settings)
        if k == "in":
            applicable.append(r)
        elif k == "unknown" and not cnt.not_applicable:
            missing = [words(c["field"]) for c in conds if not c["field"].startswith("setting.")
                       and r.get(c["field"]) is None]
            cnt.skip(f"could not be classified (no {', '.join(missing) or 'value'} read)")
    cnt.applicable = len(applicable) + cnt.skipped
    return cnt, applicable


# ---------------- per check type ----------------
def _threshold(rule, st, settings) -> Count:
    p = rule.params
    cnt, rows = _table_pool(st, p["table"], p.get("conditions"), settings)
    for doc in p.get('required_docs') or []:
        if not any(r['doc_type'] == doc for r in rows):
            cnt.skip(f"had no {label(doc)} statement")
    lb = p.get("limit_by")
    lf = p.get("limit_from")
    if lf and not templated(lf) and declared_value(st, lf) is None:
        cnt.docs = [lf["doc"]] if lf.get("doc") else TABLE_DOCS["design_params"]
        cnt.missing = f"the DPR states no {words(lf['param'])}" + (f" in the {label(lf['doc'])}" if lf.get("doc") else "")
        return cnt
    res: dict[str, str | None] = {}
    for r in rows:
        why = None
        if not _num(r.get(p["field"])):
            why = f"had no {words(p['field'], p['table'])}"
        elif lf and templated(lf) and not declared_rows(st, lf, r):
            why = f"have no designed value declared ({', '.join(param_names(lf, r)) or lf['param']})"
        elif lb:
            key = r.get(lb["field"])
            key = str(int(key)) if _num(key) and float(key).is_integer() else str(key)
            if (lb.get("map") or {}).get(key) is None:
                why = f"have a {words(lb['field'])} the rule gives no limit for"
        if why and p.get("missing_ok"):
            continue  # the rule says a missing value means "does not apply" (e.g. the last section has no next one)
        res[r["record_key"]] = why
    _tally(st, cnt, res)
    return cnt


def _presence(rule, st, settings) -> Count:
    p = rule.params
    cnt, rows = _table_pool(st, p["table"], p.get("conditions"), settings)
    targets = [r for r in _rows(st, LINK_TABLE[p["link_type"]]) if r["doc_type"] == p["target_doc"]]
    if not targets:
        cnt.docs = list(dict.fromkeys(cnt.docs + [p["target_doc"]]))
        cnt.missing = (f"nothing of this kind was read from the {label(p['target_doc'])}, so it cannot be said "
                       "what is missing from it")
        return cnt
    cnt.checked = len(rows)
    return cnt


def _within_range(rule, st, settings) -> Count:
    p = rule.params
    cnt, rows = _table_pool(st, p["table"], p.get("conditions"), settings)
    if p.get("range_table") == "project_limits":
        ranges = [r for r in _rows(st, "project_limits") if _num(r.get("start_km")) and _num(r.get("end_km"))]
        if not ranges:
            cnt.docs = TABLE_DOCS["project_limits"]
            cnt.missing = "no design chainage range (project limits) was read from any document"
            return cnt
    else:
        rdocs = p.get("range_docs") or TABLE_DOCS["listed_sections"]
        ranges = [r for r in _rows(st, "listed_sections") if r.get("kind") in p["range_kinds"]
                  and r["doc_type"] in rdocs and _num(r.get("from_km")) and _num(r.get("to_km"))]
        if not ranges and not p.get("flag_without_ranges"):
            cnt.docs = rdocs
            cnt.missing = (f"no listed sections of kind {', '.join(p['range_kinds'])} were read from "
                           f"{', '.join(label(d) for d in rdocs)}")
            return cnt
    _tally(st, cnt, {r["record_key"]: None if any(_num(r.get(f)) for f in p["chainage_fields"])
                     else "had no chainage" for r in rows})
    return cnt


def _match(rule, st, settings) -> Count:
    p = rule.params
    table = LINK_TABLE[p["link_type"]]
    rows = {r["record_key"]: r for r in _rows(st, table)}
    wildcard = p.get("doc_a") == "*" or p.get("doc_b") == "*"
    docs = sorted({r["doc_type"] for r in rows.values()}) if wildcard else [p["doc_a"], p["doc_b"]]
    cnt = Count(docs=docs or TABLE_DOCS.get(table, []),
                pool=sum(1 for r in rows.values() if p["doc_a"] == "*" or r["doc_type"] == p["doc_a"]))
    missing_docs = [label(d) for d in p.get('required_docs') or []
                    if not any(r['doc_type']==d for r in rows.values())]
    if missing_docs:
        cnt.missing = 'no cost abstract was read from ' + ', '.join(missing_docs)
        return cnt
    pairs = 0
    matched = set()
    matched_heads = set()
    for lk in st.query("SELECT key_a, key_b FROM links WHERE record_type=?", (p["link_type"],)):
        ra, rb = rows.get(lk["key_a"]), rows.get(lk["key_b"])
        if not ra or not rb:
            continue
        if not (match_docs(p, ra, rb) or match_docs(p, rb, ra)):
            continue
        if p.get("conditions") and not (_cond_ok(ra, p["conditions"], settings) and _cond_ok(rb, p["conditions"], settings)):
            continue
        pairs += 1
        if p.get("verified_only") and "verified" != ra.get("min_verification") or (
                p.get("verified_only") and "verified" != rb.get("min_verification")):
            cnt.skip("one side was not verified (for example a list row outside the project limits)")
            continue
        matched.update((ra['record_key'],rb['record_key']))
        matched_heads.add(ra.get('head'))
        present = [ra.get(f) is not None and rb.get(f) is not None for f in p["fields"]]
        if (all(present) if p["link_type"] == "project_limits" or p.get('complete_fields') else any(present)):
            cnt.checked += 1
        else:
            cnt.skip(f"matched pairs had no {', '.join(words(f) for f in p['fields'])} on one side")
    if p.get('require_all'):
        for r in rows.values():
            if r['doc_type'] in docs and r['record_key'] not in matched:
                cnt.skip('had no matching line in the other document')
    for head in p.get('required_heads') or []:
        if head not in matched_heads:
            cnt.skip(f"had no supporting/abstract pair for {head.replace('_',' ')}")
    cnt.applicable = pairs + cnt.skipped
    if not pairs:
        cnt.missing = ("fewer than two stated design chainage ranges were read" if wildcard else
                       f"no {label(p['doc_a'])} item could be matched to a {label(p['doc_b'])} item")
    return cnt


def _formula(rule, st, settings) -> Count:
    p = rule.params
    rows = _rows(st, p["table"])
    cnt = Count(docs=TABLE_DOCS.get(p["table"], []), pool=len(rows))
    if p["kind"] == "row_product":
        abc = (p["a"], p["b"], p["c"])
        for r in rows:
            have = [k for k in abc if _num(r.get(k))]
            if len(have) == 3:
                cnt.checked += 1
            elif have:  # a line with some of a, b, c: a real item we could not check
                cnt.skip(f"lines had only {', '.join(words(h) for h in have)} filled in")
    else:
        suffix = p["total_key_suffix"]
        for t in (r for r in rows if r["record_key"].endswith(suffix) and _num(r.get(p["c"]))):
            prefix = t["record_key"][: -len(suffix)]
            if any(r["record_key"].startswith(prefix + "#") and not r["record_key"].endswith(suffix)
                   and _num(r.get(p["c"])) for r in rows):
                cnt.checked += 1
            else:
                cnt.skip("totals had no parts to add up")
        if not cnt.checked and not cnt.skipped:
            cnt.missing = f"no total row (key ending {suffix}) was read"
    cnt.applicable = cnt.checked + cnt.skipped
    return cnt


def _invalid(rule, st, settings) -> Count:
    docs = rule.params.get("doc_types") or []
    if docs:
        q = ",".join("?" * len(docs))
        n = st.query(f"SELECT COUNT(*) n FROM facts WHERE superseded_by IS NULL AND doc_type IN ({q})",
                     tuple(docs))[0]["n"]
    else:
        n = st.query("SELECT COUNT(*) n FROM facts WHERE superseded_by IS NULL")[0]["n"]
    return Count(docs=docs or ["unknown"], pool=n, applicable=n, checked=n)


def _required_item(rule, st, settings) -> Count:
    data = required_item_data(rule, st)
    n = len(set(rule.params["kinds"]))
    return Count(docs=[rule.params["doc"]], pool=len(data["readable"]), applicable=n,
                 checked=n if data["readable"] else 0)


def _in_set(rule, st, settings) -> Count:
    from .checks import in_set_rows
    p = rule.params
    rows, refs = in_set_rows(rule, st)
    cnt = Count(docs=[p["doc"], p["ref_doc"]], pool=len(rows), applicable=len(rows))
    if not refs:
        cnt.docs = [p["ref_doc"]]
        cnt.missing = f"no {words(p['ref_field'], p['ref_table'])} was read from the {label(p['ref_doc'])}"
        return cnt
    cnt.checked = len(rows)
    return cnt


COUNTERS = {CheckType.threshold: _threshold, CheckType.presence: _presence, CheckType.within_range: _within_range,
            CheckType.match: _match, CheckType.formula: _formula, CheckType.invalid_value: _invalid,
            CheckType.required_item: _required_item, CheckType.in_set: _in_set}


def _skips(cnt: Count) -> str:
    return "; ".join(f"{n} {why}" for why, n in cnt.skip_notes.items())


def outcome(rule: Rule, st: Store, settings: dict, n_findings: int) -> dict:
    ct = rule.check_type
    base = {"rule_id": rule.rule_id, "rule_version": rule.version, "checked": 0, "skipped": 0, "findings": n_findings}
    if ct == CheckType.manual:
        docs = rule.params.get("docs") or []
        return {**base, "status": "not_checked", "confidence": "red",
                "reason": f"Not automated yet: officer to check {rule.params.get('what', '').strip()}. "
                          f"Where: {doc_status_any(st, docs)}."}
    if ct == CheckType.ai:
        return {**base, **_ai_outcome(rule, st)}
    if ct == CheckType.required_document:
        n = len(rule.params.get("doc_types") or [])
        return {**base, "checked": n, "status": "issues" if n_findings else "passed", "confidence": "green",
                "reason": f"package inventory read; {n} required document type(s) looked for, "
                          f"{n_findings} missing"}
    if ct == CheckType.required_item:
        from ..parsers.completeness import vocabulary
        if rule.params.get("docs"):
            groups = [(d, required_item_data(rule, st, d)) for d in rule.params["docs"]]
            missing = [label(d) for d, data in groups if not data["readable"]]
            n = len(set(rule.params["kinds"])) * sum(bool(data["readable"]) for _, data in groups)
            details = []
            for d, data in groups:
                found = [vocabulary()[k]['name'] for k in rule.params['kinds'] if data['counts'].get(k)]
                details.append(f"{label(d)}: " + (", ".join(found) or "none found"))
            return {**base, "checked": n, "status": "not_checked" if missing else "issues" if n_findings else "passed",
                    "confidence": "red" if missing else "orange" if any(data['partial'] for _,data in groups) else "green",
                    "reason": (("Could not check: " + ", ".join(missing) + " missing or unreadable. ") if missing else "")
                              + f"Looked for {n} document/items; {n_findings} missing. " + "; ".join(details)}
        data = required_item_data(rule, st)
        n = len(set(rule.params["kinds"]))
        if not data["readable"]:
            why = "document not in the package" if not data["files"] else "document present but no readable text found"
            target = "package" if rule.params["doc"] == "package" else label(rule.params["doc"])
            return {**base, "status": "not_checked", "confidence": "red", "reason": f"Could not check the {target}: {why}."}
        present = [f"{vocabulary()[k]['name']} ({'; '.join(sorted(data['sources'].get(k, set())))})"
                   for k in dict.fromkeys(rule.params["kinds"])
                   if len(data["counts"].get(k, set())) >= rule.params.get("min_count", 1)]
        note = "; some pages or files were not readable; absence must be confirmed by an officer" if data["partial"] else ""
        return {**base, "checked": n, "status": "issues" if n_findings else "passed",
                "confidence": "orange" if data["partial"] else "green",
                "reason": f"Looked for {n} items; {n_findings} missing" + note + ". Found: " + (", ".join(present) or "none")}
    cnt = COUNTERS[ct](rule, st, settings)
    base.update(checked=cnt.checked, skipped=cnt.skipped)
    noun = NOUN.get(rule.params.get("table") or LINK_TABLE.get(rule.params.get("link_type"), ""), "items")
    if ct == CheckType.invalid_value:
        noun = "values"
    status = "issues" if n_findings else "passed"
    if cnt.not_applicable:
        return {**base, "status": "nothing_to_check", "confidence": "green",
                "reason": f"Does not apply to this project: the rule {cnt.not_applicable}."}
    if cnt.missing or cnt.pool == 0:
        why = cnt.missing or f"no {noun} were read"
        return {**base, "status": "not_checked", "confidence": "red",
                "reason": f"Could not check: {why}. {doc_status(st, cnt.docs)}. Officer to check by hand."}
    if cnt.applicable == 0:
        return {**base, "status": "nothing_to_check", "confidence": "orange",
                "reason": f"None of the {cnt.pool} {noun} read from "
                          f"{', '.join(label(d) for d in cnt.docs) or 'the package'} match this rule "
                          f"({cnt.conds}); confirm there really are none."}
    if cnt.checked == 0:
        return {**base, "status": "not_checked", "confidence": "red",
                "reason": f"Could not check: {_skips(cnt)}. Officer to check by hand."}
    if cnt.skipped:
        total = cnt.checked + cnt.skipped
        return {**base, "status": status, "confidence": "orange",
                "reason": f"Checked {cnt.checked} of {total} {noun}; {_skips(cnt)}. Those were not checked."}
    return {**base, "status": status, "confidence": "green",
            "reason": f"Checked all {cnt.checked} {noun}" + (f" ({cnt.conds})" if cnt.conds else "") + "."}


def _ai_outcome(rule: Rule, st: Store) -> dict:
    """AI checks are never plain green: a satisfied answer is an orange 'AI suggestion' with its verified quote."""
    from .checks import AI_WORDS, ai_evidence, ai_row
    row = ai_row(st, rule)
    q = rule.params.get("question", "").strip()
    if not row:
        last = st.query("SELECT status FROM run_log WHERE step='llm' ORDER BY id DESC LIMIT 1")
        status = last[0]["status"] if last else "skipped_no_key"
        why = {"disabled": "the AI was switched off when the package was read (set GEMINI_API_KEY and rebuild)",
               "used": "the AI step gave no answer to this question (see the run log)",
               "partial_error": "the AI step failed for some questions (see the run log)",
               "error": "the AI step failed (see the run log)"}.get(
            status, "no GEMINI_API_KEY was set when the package was read")
        return {"status": "not_checked", "confidence": "red", "checked": 0,
                "reason": f"AI check not run: {why}. Officer to check by hand: {q}"}
    _, quotes = ai_evidence(st, row["record_key"])
    words = AI_WORDS.get(row["answer"], "AI suggestion")
    searched = f"{row.get('n_passages') or 0} passages searched (pages {row.get('pages_searched') or '-'})"
    detail = f" Evidence: {quotes} (each quote found on its page)." if quotes else f" {searched}."
    return {"status": "passed" if row["answer"] == "yes" else "issues", "confidence": "orange", "checked": 1,
            "reason": f"{words}. {row.get('reason') or ''}{detail} Officer to confirm."}


def doc_status_any(st: Store, docs: list[str]) -> str:
    """For manual checks: name the files present, or say the document is not in the package."""
    parts = []
    for d in dict.fromkeys(docs):
        names = [r["name"] for r in st.query("SELECT name FROM files WHERE doc_type=? ORDER BY name", (d,))]
        parts.append(f"{label(d)} ({', '.join(names[:3])})" if names else f"{label(d)} — not in the package")
    return "; ".join(parts) or "the package"
