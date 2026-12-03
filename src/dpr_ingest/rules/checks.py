"""The eight check types. Each reads a rule's params and the package's flat tables and returns hits.

A hit is raw evidence (record keys, fact ids, values). The engine turns hits into findings.
Missing or unreadable values never produce a compliance hit: they are left to the data-quality rule."""
from __future__ import annotations

import json
import operator
from typing import Any, Callable

from pydantic import BaseModel, Field

from ..store import FLAT_TABLES, Store
from .model import CheckType, Condition, Rule

CHAINAGE_COLS = ("ch_km", "hip_km", "pvi_km", "start_km", "from_km")
_OPS: dict[str, Callable[[Any, Any], bool]] = {
    "=": lambda a, b: _eq(a, b), "!=": lambda a, b: not _eq(a, b),
    "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
    "in": lambda a, b: any(_eq(a, x) for x in (b or [])), "not in": lambda a, b: not any(_eq(a, x) for x in (b or [])),
}


class Hit(BaseModel):
    record_keys: list[str]
    fact_ids: list[int] = Field(default_factory=list)
    values: dict = Field(default_factory=dict)
    limit: Any = None
    doc_types: list[str] = Field(default_factory=list)
    chainage_km: float | None = None


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _eq(a, b) -> bool:
    if _num(a) and _num(b):
        return abs(a - b) < 1e-9
    return str(a).strip().lower() == str(b).strip().lower()


def _rows(st: Store, table: str) -> list[dict]:
    if table not in FLAT_TABLES:  # table names come from editable rules: never put an unknown one into SQL
        raise ValueError(f"unknown table {table!r}")
    return st.query(f'SELECT * FROM "{table}" ORDER BY doc_type, record_key')


def _cond_ok(row: dict, conds: list, settings: dict) -> bool:
    for c in conds or []:
        c = Condition.model_validate(c)
        left = settings.get(c.field[8:]) if c.field.startswith("setting.") else row.get(c.field)
        if left is None:
            return False
        try:
            if not _OPS[c.op](left, c.value):
                return False
        except TypeError:
            return False
    return True


def _field_fact_ids(st: Store, row: dict, fields: list[str]) -> list[int]:
    ids = json.loads(row.get("fact_ids_json") or "[]")
    if not ids:
        return []
    # flat columns are named after fields except a few (type <- structure_type, status <- remarks)
    alias = {"type": "structure_type", "status": "remarks"}
    want = {alias.get(f, f) for f in fields}
    if row.get("param") and want & {"value", "param"}:
        want.add(row["param"])  # design_params: one fact per row, its field is the parameter's name
    q = ",".join("?" * len(ids))
    return [r["id"] for r in st.query(f"SELECT id, field FROM facts WHERE id IN ({q})", tuple(ids))
            if r["field"] in want]


def _chainage(row: dict) -> float | None:
    for c in CHAINAGE_COLS:
        if _num(row.get(c)):
            return row[c]
    return None


def _clean(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.endswith("_json")}


# ---------------- threshold ----------------
class _Fill(dict):
    def __missing__(self, k):
        raise KeyError(k)


def templated(lf: dict | None) -> bool:
    """limit_from whose param depends on the row ('{design_param}') or is a list of candidates."""
    if not lf:
        return False
    prm = lf.get("param")
    return isinstance(prm, list) or "{" in str(prm or "")


def param_names(lf: dict, row: dict | None = None) -> list[str]:
    """The declared parameter name(s) for this row; placeholders are filled from the row's fields."""
    prm = lf.get("param")
    names = prm if isinstance(prm, list) else [prm]
    out = []
    for n in names:
        try:
            out.append(str(n).format_map(_Fill({k: ("" if v is None else v) for k, v in (row or {}).items()})))
        except (KeyError, ValueError, IndexError):
            continue
    return [n for n in out if n]


def declared_rows(st: Store, lf: dict, row: dict | None = None) -> list[dict]:
    """Values the DPR itself declares (design_params rows) that a rule's limit comes from."""
    names = param_names(lf, row)
    return [r for r in _rows(st, "design_params") if r.get("param") in names
            and (not lf.get("doc") or r["doc_type"] == lf["doc"]) and _num(r.get("value"))]


def declared_value(st: Store, lf: dict) -> dict | None:
    """A single declared value (non-templated limit_from); None if not declared."""
    rows = declared_rows(st, lf)
    return rows[0] if rows else None


def _breach(op: str, v: float, limit: float, tol: float) -> bool:
    t = tol + 1e-9 * max(1.0, abs(limit))  # 0.033*100 must not count as 'more than 3.3'
    return {">=": v < limit - t, ">": v <= limit - t, "<=": v > limit + t, "<": v >= limit + t,
            "=": abs(v - limit) > t}[op]


def check_threshold(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    field, op, tol, scale = p["field"], p["op"], float(p.get("tolerance", 0) or 0), float(p.get("scale", 1) or 1)
    lb = p.get("limit_by")
    lf = p.get("limit_from")
    per_row = templated(lf)
    declared = declared_value(st, lf) if lf and not per_row else None
    if lf and not per_row and declared is None:
        return []  # the DPR declares no such value: nothing to compare with (the outcome says so)
    hits = []
    for row in _rows(st, p["table"]):
        v = row.get(field)
        if not _num(v) or not _cond_ok(row, p.get("conditions"), settings):
            continue
        v = v * scale
        if p.get("abs"):
            v = abs(v)
        cites: list[dict] = []
        if lb:
            key = row.get(lb["field"])
            key = str(int(key)) if _num(key) and float(key).is_integer() else str(key)
            limit = (lb.get("map") or {}).get(key)
            if limit is None:
                continue
            breach = _breach(op, v, limit, tol)
        elif per_row:
            cands = declared_rows(st, lf, row)
            if not cands:
                continue  # nothing declared for this row (the outcome counts it)
            vals = sorted({c["value"] for c in cands})
            if op == "=":  # any of the declared values will do
                breach = all(_breach("=", v, c, tol) for c in vals)
                limit = vals[0] if len(vals) == 1 else ", ".join(f"{x:g}" for x in vals)
            else:
                limit = vals[0]
                breach = _breach(op, v, limit, tol)
            cites = cands
        elif declared is not None:
            limit = declared["value"]
            breach = _breach(op, v, limit, tol)
            cites = [declared]
        else:
            limit = p["limit"]
            breach = _breach(op, v, limit, tol)
        if breach:
            used = [field] + [c["field"] for c in p.get("conditions") or [] if not c["field"].startswith("setting.")]
            if lb:
                used.append(lb["field"])
            ids = _field_fact_ids(st, row, used)
            for c in cites:  # cite where the DPR declares the limit (evidence only: not a merge key)
                ids += json.loads(c.get("fact_ids_json") or "[]")
            hits.append(Hit(record_keys=[row["record_key"]], fact_ids=ids,
                            values={**_clean(row), "value": round(v, 4), "field": field}, limit=limit,
                            doc_types=[row["doc_type"]], chainage_km=_chainage(row)))
    return hits


# ---------------- invalid values ----------------
def _where(st: Store, fact_id: int) -> str:
    s = st.sources(fact_id)
    if not s:
        return ""
    s = s[0]
    return f"{s['file_name']} {s['sheet']}!{s['cell']}" if s["sheet"] else f"{s['file_name']} p.{s['page']}"


def check_invalid_value(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    pats = {x.strip().lower() for x in p.get("patterns") or []}
    excl = {x.strip().lower() for x in p.get("exclude_patterns") or []}
    docs = p.get("doc_types") or []
    hits = []
    for f in st.facts():
        if docs and f["doc_type"] not in docs:
            continue
        raw = (f["value_raw"] or "").strip().lower()
        hit = raw in pats or (p.get("include_unparseable") and f["reason"] == "unparseable" and raw not in excl)
        if hit:
            hits.append(Hit(record_keys=[f["record_key"]], fact_ids=[f["id"]],
                            values={"field": f["field"], "value_raw": f["value_raw"], "where": _where(st, f["id"]),
                                    "record_type": f["record_type"]},
                            doc_types=[f["doc_type"]]))
    return hits


# ---------------- required documents ----------------
def check_required_document(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    from .outcome import label
    have = {r["doc_type"] for r in st.query("SELECT DISTINCT doc_type FROM files")}
    return [Hit(record_keys=[f"package:{d}"], values={"doc_type": d,
                **({"name": label(d)} if "{name}" in rule.message_template else {})}) for d in rule.params["doc_types"]
            if d not in have]


# ---------------- cross-document ----------------
LINK_TABLE = {"structure": "structures", "tcs_segment": "tcs_segments", "h_curve": "h_curves",
              "design_param": "design_params", "facility": "facilities",
              "junction": "junctions", "feature": "feature_counts", "cost_line": "cost_lines",
              "land": "land_areas", "length": "project_lengths", "clearance": "clearances",
              "project_limits": "project_limits", "vdf_survey": "vdfs", "vdf_used": "vdfs", "env_length": "env_lengths",
              "cost_comparison": "cost_comparisons", "economic_cost": "economic_costs",
              "sign_count": "sign_counts"}


def in_set_rows(rule: Rule, st: Store) -> tuple[list[dict], list[float]]:
    """(rows of the checked document that have the value, the reference document's values)."""
    p = rule.params
    rows = [r for r in _rows(st, p["table"]) if r["doc_type"] == p["doc"] and _num(r.get(p["field"]))]
    refs = [float(r[p["ref_field"]]) for r in _rows(st, p["ref_table"])
            if r["doc_type"] == p["ref_doc"] and _num(r.get(p["ref_field"]))]
    return rows, refs


def check_in_set(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    """Each value must equal (within tolerance) one of the reference document's values. Used where the two documents
    name their sections differently, so no link can pair them; no reference values means nothing is said."""
    p = rule.params
    rows, refs = in_set_rows(rule, st)
    if not refs:
        return []
    tol = float(p.get("tolerance", 0))
    hits = []
    for r in rows:
        v = float(r[p["field"]])
        if any(abs(v - x) <= tol + 1e-9 for x in refs):
            continue
        shown = ", ".join(f"{x:g}" for x in sorted(set(round(x, 1) for x in refs)))
        hits.append(Hit(record_keys=[r["record_key"]], fact_ids=_field_fact_ids(st, r, [p["field"]]),
                        values={**_clean(r), "value": r[p["field"]], "refs": shown}, doc_types=[r["doc_type"]]))
    return hits


def _by_key(st: Store, table: str) -> dict[str, dict]:
    return {r["record_key"]: r for r in _rows(st, table)}


def _links(st: Store, link_type: str) -> list[tuple[str, str]]:
    return [(r["key_a"], r["key_b"]) for r in st.query("SELECT key_a, key_b FROM links WHERE record_type=?",
                                                       (link_type,))]


def _same(a, b, tol: float) -> bool:
    if _num(a) and _num(b):
        return abs(a - b) <= tol + 1e-9
    return " ".join(str(a).lower().split()) == " ".join(str(b).lower().split())


def check_match(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    rows = _by_key(st, LINK_TABLE[p["link_type"]])
    tol = float(p.get("tolerance", 0) or 0)
    hits = []
    for ka, kb in _links(st, p["link_type"]):
        ra, rb = rows.get(ka), rows.get(kb)
        if not ra or not rb:
            continue
        if p.get("conditions") and not (_cond_ok(ra, p["conditions"], settings) and _cond_ok(rb, p["conditions"], settings)):
            continue
        if p.get("verified_only") and not (ra.get("min_verification") == rb.get("min_verification") == "verified"):
            continue  # e.g. a count over list rows outside the project limits: not this project's list
        if p["doc_a"] != p["doc_b"] and ra["doc_type"] == p["doc_b"] and rb["doc_type"] == p["doc_a"]:
            ra, rb = rb, ra
        if not match_docs(p, ra, rb):
            if not match_docs(p, rb, ra):
                continue
            ra, rb = rb, ra
        for f in p["fields"]:
            va, vb = ra.get(f), rb.get(f)
            if va is None or vb is None or _same(va, vb, tol):
                continue
            hits.append(Hit(record_keys=[ra["record_key"], rb["record_key"]],
                            fact_ids=_field_fact_ids(st, ra, [f]) + _field_fact_ids(st, rb, [f]),
                            values={**_clean(ra), "field": f, "a": va, "b": vb,
                                    **({"cost_name": str(ra.get('head') or 'supporting estimate').replace('_',' ')}
                                       if p['link_type']=='cost_comparison' else {}),
                                    **({"field_name": {"start_km": "start chainage", "end_km": "end chainage"}.get(f, f)}
                                       if p["link_type"] == "project_limits" else
                                      {"field_name": {"rate_pct": "stated rate (%)", "base": "stated computation base"}.get(f, f)}
                                      if p["link_type"] == "cost_line" else {}),
                                    "key_b": rb["record_key"], "where_b": rb["record_key"].split("@", 1)[-1],
                                    "doc_a": ra["doc_type"].replace("_", " ") if p["doc_a"] == "*" else p["doc_a"],
                                    "doc_b": rb["doc_type"].replace("_", " ") if p["doc_b"] == "*" else p["doc_b"]},
                            doc_types=[ra["doc_type"], rb["doc_type"]], chainage_km=_chainage(ra) or _chainage(rb)))
    return hits


def match_docs(params: dict, a: dict, b: dict) -> bool:
    """An explicit wildcard compares all documents, including separate files of one type."""
    return all(want == "*" or want == row["doc_type"]
               for want, row in ((params["doc_a"], a), (params["doc_b"], b)))


def required_item_data(rule: Rule, st: Store, doc: str | None = None) -> dict:
    """One shared source/read/count calculation for findings and their outcome."""
    import re
    doc = doc or rule.params["doc"]
    files = st.query("SELECT * FROM files" + (" WHERE doc_type=?" if doc != "package" else ""),
                     (doc,) if doc != "package" else ())
    if doc == "package":
        files = [f for f in files if re.search(r"\.(?:pdf|png|jpe?g|tiff?)$", f["name"], re.I)]
    chunks = {r["file_id"] for r in st.query("SELECT DISTINCT file_id FROM chunks WHERE length(trim(text)) > 0")}
    # Workbooks have verified cells instead of PDF/deck search chunks.
    cell_files = {r["file_id"] for r in st.query(
        "SELECT DISTINCT s.file_id FROM sources s JOIN facts f ON f.id=s.fact_id "
        "WHERE s.sheet IS NOT NULL AND f.verification='verified' AND f.superseded_by IS NULL")}
    readable = [f for f in files if f["file_id"] in chunks or f["file_id"] in cell_files]
    rows = [r for r in _rows(st, "report_items") if r.get("found") == "yes"
            and (doc == "package" or r["doc_type"] == doc)]
    counts, sources = {}, {}
    for r in rows:
        ids = json.loads(r.get("fact_ids_json") or "[]")
        src = [s for i in ids for s in st.sources(i)]
        files_for_row = {s["file_id"] for s in src}
        counts.setdefault(r["kind"], set()).update(files_for_row)
        sources.setdefault(r["kind"], set()).update(
            f"{s['file_name']} {s['sheet']}!{s['cell']}" if s.get('sheet') else
            f"{s['file_name']} p.{s['page']}" for s in src if s.get("page") or s.get('sheet'))
    partial = (len(readable) < len(files)
               or any(json.loads(f["notes"] or "{}").get("scanned_pages") for f in files)
               or any(r.get("min_verification") != "verified" for r in rows))
    return {"files": files, "readable": readable, "partial": partial, "counts": counts, "sources": sources}


def check_required_item(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    from ..parsers.completeness import vocabulary
    from .outcome import label
    p = rule.params
    hits = []
    for doc in p.get("docs") or [p["doc"]]:
        data = required_item_data(rule, st, doc)
        if not data["readable"]:
            continue
        hits += [Hit(record_keys=[f"required_item:{doc}:{kind}"],
                     values={"kind": kind, "name": vocabulary()[kind]["name"],
                             "doc_label": "package" if doc == "package" else label(doc),
                             "count": len(data["counts"].get(kind, set())), "minimum": p.get("min_count", 1)},
                     doc_types=[] if doc == "package" else [doc])
                 for kind in dict.fromkeys(p["kinds"])
                 if len(data["counts"].get(kind, set())) < p.get("min_count", 1)]
    return hits


def check_presence(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    doc_of = {k: r["doc_type"] for k, r in _by_key(st, LINK_TABLE[p["link_type"]]).items()}
    linked: set[str] = set()
    for a, b in _links(st, p["link_type"]):
        if doc_of.get(b) == p["target_doc"]:
            linked.add(a)
        if doc_of.get(a) == p["target_doc"]:
            linked.add(b)
    targets = [r for r in _rows(st, LINK_TABLE[p["link_type"]]) if r["doc_type"] == p["target_doc"]]
    if not targets:  # nothing read from the target document: we cannot say anything is missing from it
        return []
    near_km = float(p.get("nearby_km", 0.05))
    id_fields = ["ch_km", "from_km", "to_km", "type", "tcs_code", "hip_km", "start_km", "total_span_m"]
    hits = []
    for row in _rows(st, p["table"]):
        if not _cond_ok(row, p.get("conditions"), settings) or row["record_key"] in linked:
            continue
        ch = _chainage(row)
        near = sorted((r for r in targets if ch is not None and _num(_chainage(r))
                       and abs(_chainage(r) - ch) <= near_km), key=lambda r: abs(_chainage(r) - ch))[:2]
        nearby = "; ".join(f"{r.get('type') or r.get('tcs_code') or ''} at {_chainage(r):.3f} km".strip()
                           for r in near) or "nothing within {:.0f} m".format(near_km * 1000)
        hits.append(Hit(record_keys=[row["record_key"]] + [r["record_key"] for r in near],
                        fact_ids=_field_fact_ids(st, row, id_fields)
                        + [i for r in near for i in _field_fact_ids(st, r, id_fields)],
                        values={**_clean(row), "target_doc": p["target_doc"], "nearby": nearby,
                                "issue": (f"appears on the {p['target_doc'].replace('_', ' ')} under a different type "
                                          f"({nearby})") if near else
                                f"has no matching item in the {p['target_doc'].replace('_', ' ')} ({nearby})",
                                "other_type_nearby": bool(near)},
                        doc_types=[row["doc_type"]] + [r["doc_type"] for r in near][:1], chainage_km=ch))
    return hits


def check_within_range(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    tol = float(p.get("tolerance_km", 0) or 0)
    if p.get("range_table") == "project_limits":  # the DPR's stated design chainage range(s)
        ranges = [{**r, "from_km": r["start_km"], "to_km": r["end_km"]} for r in _rows(st, "project_limits")
                  if _num(r.get("start_km")) and _num(r.get("end_km"))]
    else:
        ranges = [r for r in _rows(st, "listed_sections")
                  if r.get("kind") in p["range_kinds"] and (not p.get("range_docs") or r["doc_type"] in p["range_docs"])
                  and _num(r.get("from_km")) and _num(r.get("to_km")) and _cond_ok(r, p.get("range_conditions"), settings)]
    if not ranges and not p.get("flag_without_ranges"):
        return []  # no listed sections read: "outside every section" would be true of everything
    mf = p.get("match_field") or {}
    hits = []
    for row in _rows(st, p["table"]):
        if not _cond_ok(row, p.get("conditions"), settings):
            continue
        pts = [row[f] for f in p["chainage_fields"] if _num(row.get(f))]
        if not pts:
            continue
        ok = any(all(r["from_km"] - tol <= x <= r["to_km"] + tol for x in pts)
                 and (not mf or _same(row.get(mf["row"]), r.get(mf["range"]), 0)) for r in ranges)
        if ok:
            continue
        near = min(ranges, key=lambda r: min(abs(pts[0] - r["from_km"]), abs(pts[0] - r["to_km"])), default=None)
        used = list(p["chainage_fields"]) + [c["field"] for c in p.get("conditions") or []
                                             if not c["field"].startswith("setting.")] + ([mf["row"]] if mf else [])
        hits.append(Hit(record_keys=[row["record_key"]], fact_ids=_field_fact_ids(st, row, used),
                        values={**_clean(row), "nearest_range": f"{near['from_km']:.3f}–{near['to_km']:.3f} km"
                                if near else "none listed"},
                        doc_types=[row["doc_type"]], chainage_km=pts[0]))
    return hits


# ---------------- arithmetic ----------------
def check_formula(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    tol = float(p.get("tolerance", 0) or 0)
    rows = _rows(st, p["table"])
    hits = []
    if p["kind"] == "row_product":
        a, b, c = p["a"], p["b"], p["c"]
        for r in rows:
            if not all(_num(r.get(k)) for k in (a, b, c)):
                continue
            expected = r[a] * r[b]
            if abs(expected - r[c]) > tol:
                hits.append(Hit(record_keys=[r["record_key"]], fact_ids=_field_fact_ids(st, r, [a, b, c]),
                                values={**_clean(r), "expected": round(expected, 2)}, limit=tol,
                                doc_types=[r["doc_type"]]))
        return hits
    c, suffix = p["c"], p["total_key_suffix"]
    for total in (r for r in rows if r["record_key"].endswith(suffix) and _num(r.get(c))):
        prefix = total["record_key"][: -len(suffix)]
        members = [r for r in rows if r["record_key"].startswith(prefix + "#") and not r["record_key"].endswith(suffix)
                   and _num(r.get(c)) and _cond_ok(r, p.get("member_conditions"), settings)]
        if not members:
            continue
        expected = sum(r[c] for r in members)
        if abs(expected - total[c]) > tol:
            hits.append(Hit(record_keys=[total["record_key"]] + [r["record_key"] for r in members],
                            fact_ids=_field_fact_ids(st, total, [c]) + [i for r in members
                                                                       for i in _field_fact_ids(st, r, [c])],
                            values={"expected": round(expected, 2), "total": total[c], "members": len(members),
                                    "label": total.get("label")}, limit=tol, doc_types=[total["doc_type"]]))
    return hits


AI_WORDS = {"yes": "AI suggestion: satisfied", "partly": "AI suggestion: only partly satisfied",
            "no": "AI suggestion: not satisfied", "not_found": "AI suggestion: no statement found",
            "unsupported": "AI suggestion that could not be backed by the document's own words"}


def ai_row(st: Store, rule: Rule) -> dict | None:
    key = f"ai:{rule.rule_id}"
    return next((r for r in _rows(st, "ai_answers") if r["record_key"] == key), None)


def ai_evidence(st: Store, key: str) -> tuple[list[int], str]:
    """Fact ids of an AI answer and its quotes as '"..." (Main Report p. 39)'."""
    facts = st.query("SELECT id, field, value_raw FROM facts WHERE record_type='ai_answer' AND record_key=? "
                     "AND superseded_by IS NULL ORDER BY id", (key,))
    quotes = []
    for f in facts:
        if f["field"].startswith("quote_"):
            s = st.query("SELECT doc_type, page FROM sources WHERE fact_id=? LIMIT 1", (f["id"],))
            where = f" ({s[0]['doc_type'].replace('_', ' ')} p. {s[0]['page']})" if s else ""
            quotes.append(f'"{f["value_raw"]}"{where}')
    return [f["id"] for f in facts], "; ".join(quotes)


def check_ai(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    row = ai_row(st, rule)
    if not row or row.get("answer") in (None, "yes"):
        return []  # not run (the outcome says so) or satisfied (an orange 'AI suggestion' outcome, no finding)
    ids, quotes = ai_evidence(st, row["record_key"])
    evidence = (f"Evidence: {quotes}." if quotes else
                f"Searched {row.get('n_passages') or 0} passages (pages {row.get('pages_searched') or '-'}).")
    return [Hit(record_keys=[row["record_key"]], fact_ids=ids, doc_types=[row["doc_type"]],
                values={"answer": row["answer"], "answer_words": AI_WORDS.get(row["answer"], "AI suggestion"),
                        "reason": row.get("reason") or "", "evidence": evidence})]


def check_manual(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    return []  # not automated: the rule's outcome tells the officer to check it by hand


CHECKS: dict[CheckType, Callable[[Rule, Store, dict], list[Hit]]] = {
    CheckType.match: check_match,
    CheckType.presence: check_presence,
    CheckType.within_range: check_within_range,
    CheckType.formula: check_formula,
    CheckType.threshold: check_threshold,
    CheckType.invalid_value: check_invalid_value,
    CheckType.required_document: check_required_document,
    CheckType.required_item: check_required_item,
    CheckType.manual: check_manual,
    CheckType.ai: check_ai,
    CheckType.in_set: check_in_set,
}
