"""Rule engine: run every enabled rule, merge hits about the same object, store findings.

Merging: if one rule hits two mentions of the same thing (e.g. a curve in the curve report AND on the
drawing, joined by a part 1 link), the officer sees ONE finding citing both sources."""
from __future__ import annotations

import hashlib
import json
import string
from datetime import datetime, timezone

from ..store import Store
from .appdb import AppDB
from .checks import CHECKS, Hit
from .model import SEVERITY_RANK, Rule
from .outcome import outcome as rule_outcome

PREFIX = "Machine-generated finding — for officer review. "
AI_METHODS = {"llm_claim", "llm_map", "llm_link", "vision", "ocr", "symbol"}
CONFIDENCE = ("green", "orange", "red")


def assess(rule: Rule, group: list[Hit], st: Store) -> tuple[str, str]:
    """How sure are we? green = every cited value re-checked at source, exact reading, plain rule;
    orange = something partial (a flagged value, AI/image reading, absence, fuzzy link, interpretive rule);
    red = the finding is about a value we could not read reliably."""
    p = rule.params
    if rule.check_type.value == "invalid_value" and p.get("include_unparseable"):
        return "red", "the tool could not read this value reliably; an officer must read the source"
    ids = sorted({i for h in group for i in h.fact_ids})
    facts = [st.fact(i) for i in ids]
    facts = [f for f in facts if f]
    reasons = []
    pattern_rule = rule.check_type.value == "invalid_value"
    flagged = [f for f in facts if f["verification"] != "verified"
               and not (pattern_rule and f["reason"] == "unparseable")]
    if any(f["verification"] == "failed" for f in facts):
        return "red", "a cited value failed its source check"
    if flagged:
        reasons.append(f"{len(flagged)} of {len(facts)} cited values flagged for a check "
                       f"({', '.join(sorted({f['reason'] or 'needs check' for f in flagged}))})")
    ai = [f for f in facts if f["method"] in AI_METHODS]
    if ai:
        reasons.append(f"{len(ai)} value(s) read by AI or from an image")
    if any(h.values.get("other_type_nearby") for h in group):
        reasons.append("an item exists at this chainage under another type; which document is right needs a person")
    if any("nothing within" in str(h.values.get("nearby", "")) for h in group):
        reasons.append("relies on absence: no matching label was found in the target document, which could also "
                       "mean the tool missed it")
    keys = sorted({k for h in group for k in h.record_keys})
    if keys:
        q = ",".join("?" * len(keys))
        fuzzy = st.query(f"SELECT reason FROM links WHERE (key_a IN ({q}) OR key_b IN ({q})) AND "
                         "(reason LIKE '%generic%' OR reason LIKE '%ambiguous%')", tuple(keys) * 2)
        if fuzzy:
            reasons.append("documents matched by a loose link (" + fuzzy[0]["reason"] + ")")
    if p.get("confidence_cap") == "orange":
        reasons.append(p.get("confidence_note") or "the rule is an interpretation to confirm")
    if reasons:
        return "orange", "; ".join(reasons)
    if not facts:
        return "green", "based on the package contents (no document values involved)"
    return "green", f"all {len(facts)} cited values verified at their page or cell; exact reading; plain rule"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:16]


def fmt_ch(km) -> str:
    if not isinstance(km, (int, float)) or isinstance(km, bool):
        return "—"
    m = round(km * 1000)
    return f"{m // 1000}+{m % 1000:03d}"


def _fmt_val(v):
    if isinstance(v, float):
        return f"{v:,.3f}".rstrip("0").rstrip(".") if abs(v) < 1e6 else f"{v:,.2f}"
    return v


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def render_message(rule: Rule, hit: Hit) -> str:
    vals = {k: _fmt_val(v) for k, v in hit.values.items()}
    vals.update(limit=_fmt_val(hit.limit), chainage=fmt_ch(hit.chainage_km))
    try:
        return string.Formatter().vformat(rule.message_template, (), _Safe(vals))
    except Exception:  # noqa: BLE001 — a bad template or value must never stop a rule run
        return rule.message_template


# ---------------- merging ----------------
def _groups(st: Store, hits: list[Hit]) -> list[list[Hit]]:
    parent: dict[str, str] = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    keys = {k for h in hits for k in h.record_keys}
    for h in hits:
        for k in h.record_keys[1:]:
            union(h.record_keys[0], k)
    for r in st.query("SELECT key_a, key_b FROM links"):
        if r["key_a"] in keys and r["key_b"] in keys:
            union(r["key_a"], r["key_b"])
    out: dict[str, list[Hit]] = {}
    for h in hits:
        out.setdefault(find(h.record_keys[0]), []).append(h)
    return list(out.values())


def _finding(rule: Rule, group: list[Hit], st: Store | None = None) -> dict:
    keys = sorted({k for h in group for k in h.record_keys})
    facts = sorted({i for h in group for i in h.fact_ids})
    docs = sorted({d for h in group for d in h.doc_types})
    if rule.params.get("group_all") or rule.params.get("group_by"):  # one finding per group; {count}, {span} filled
        chs = sorted(h.chainage_km for h in group if h.chainage_km is not None)
        span = f"{fmt_ch(chs[0])} to {fmt_ch(chs[-1])}" if chs else "see list"
        first = group[0].model_copy(update={"values": {**group[0].values, "count": len(group), "span": span}})
        msgs = [render_message(rule, first)]
    elif len({str(h.values.get("field")) for h in group}) <= 1:
        msgs = [render_message(rule, group[0])]  # same item seen in several documents: say it once
        merged_docs = sorted({d for h in group for d in h.doc_types[:1]})
        if len(group) > 1 and len(merged_docs) > 1:  # really the same item, found in several documents
            msgs.append(f"(Same item in: {', '.join(merged_docs)}.)")
    else:
        msgs = list(dict.fromkeys(render_message(rule, h) for h in group))
    values = [{k: v for k, v in h.values.items() if not isinstance(v, (dict, list))} for h in group]
    chs = [h.chainage_km for h in group if h.chainage_km is not None]
    conf, conf_why = assess(rule, group, st) if st is not None else ("orange", "not assessed")
    return {"confidence": conf, "confidence_reason": conf_why, "rule_id": rule.rule_id, "rule_version": rule.version, "severity": rule.severity,
            "category": rule.category, "title": rule.title, "message": PREFIX + " ".join(msgs),
            "record_keys": keys, "fact_ids": facts, "values": values, "limit": group[0].limit,
            "clause": rule.clause, "clause_source": rule.clause_source, "clause_page": rule.clause_page,
            "suggested_fix": rule.suggested_fix, "chainage_km": min(chs) if chs else None, "doc_types": docs,
            "fingerprint": _sha(rule.rule_id + "|" + ",".join(keys)),
            "evidence_hash": _sha(json.dumps(values, sort_keys=True, default=str))}


def declared_deviation(rule: Rule, st: Store) -> dict | None:
    """A Schedule D deviation row whose item/description mentions one of the rule's keywords."""
    kws = [k.lower() for k in rule.params.get("deviation_keywords") or []]
    if not kws:
        return None
    try:
        rows = st.query('SELECT * FROM "deviations"')
    except Exception:  # noqa: BLE001 — package built before deviations were parsed
        return None
    for d in rows:
        text = f"{d.get('item') or ''} {d.get('description') or ''}".lower()
        if any(k in text for k in kws):
            return d
    return None


def _apply_deviation(f: dict, dev: dict | None) -> dict:
    if not dev:
        return f
    note = (f" Declared as a deviation in Schedule D (Sr {dev.get('sr')}, clause {dev.get('clause')}: "
            f"{str(dev.get('item') or '').strip()}). Severity lowered from {f['severity']} to Advisory; the officer "
            f"should confirm the deviation is justified.")
    f = {**f, "severity": "Advisory", "message": f["message"] + note}
    f["fact_ids"] = sorted(set(f["fact_ids"]) | set(json.loads(dev.get("fact_ids_json") or "[]")))
    f["record_keys"] = sorted(set(f["record_keys"]) | {dev["record_key"]})
    return f


def evaluate(rule: Rule, st: Store, settings: dict) -> list[dict]:
    dev = declared_deviation(rule, st)
    return [_apply_deviation(f, dev) for f in _evaluate(rule, st, settings)]


def _evaluate(rule: Rule, st: Store, settings: dict) -> list[dict]:
    hits = CHECKS[rule.check_type](rule, st, settings)
    if rule.params.get("group_all"):
        return [_finding(rule, hits, st)] if hits else []
    if rule.params.get("group_by"):  # one finding per value of a field (e.g. per workbook sheet)
        by: dict[str, list[Hit]] = {}
        for h in hits:
            by.setdefault(str(h.values.get(rule.params["group_by"])), []).append(h)
        return [_finding(rule, g, st) for g in by.values()]
    return [_finding(rule, g, st) for g in _groups(st, hits)]


# ---------------- runs ----------------
def run_rules(app: AppDB, project_id: int, triggered_by: str) -> int:
    with app.lock:
        proj = app.project(project_id)
        st = Store(proj["package_db"])
        settings = app.get_settings(project_id)
        rules = app.current_rules(enabled_only=True)
        run_id = app.x("INSERT INTO runs(project_id, started_at, triggered_by, rules_snapshot_json) VALUES(?,?,?,?)",
                       (project_id, _now(), triggered_by, json.dumps([[r.rule_id, r.version] for r in rules])))
        counts: dict = {}
        for off in (r for r in app.current_rules() if not r.enabled):  # listed, so a switched-off check is visible
            _save_outcome(app, run_id, project_id, {
                "rule_id": off.rule_id, "rule_version": off.version, "status": "not_checked", "confidence": "red",
                "checked": 0, "skipped": 0, "findings": 0,
                "reason": f"Switched off on the Rules screen, so not checked. {off.clause}. Officer to check by hand, "
                          "or switch it on once its limits are confirmed."})
        for rule in rules:
            try:
                produced = evaluate(rule, st, settings)
            except Exception as exc:  # noqa: BLE001 — one bad rule must not stop the others; it is reported
                err = f"{type(exc).__name__}: {exc}"[:200]
                counts.setdefault("rule_errors", {})[rule.rule_id] = err
                _save_outcome(app, run_id, project_id, {
                    "rule_id": rule.rule_id, "rule_version": rule.version, "status": "not_checked",
                    "confidence": "red", "checked": 0, "skipped": 0, "findings": 0,
                    "reason": f"Could not check: the check stopped with an error ({err}). Officer to check by hand."})
                continue
            try:
                out = rule_outcome(rule, st, settings, n_findings=len(produced))
            except Exception as exc:  # noqa: BLE001 — never lose the findings because the summary failed
                out = {"rule_id": rule.rule_id, "rule_version": rule.version, "status": "issues" if produced
                       else "passed", "confidence": "orange", "checked": 0, "skipped": 0, "findings": len(produced),
                       "reason": f"The check ran, but what it covered could not be counted ({type(exc).__name__})."}
            _save_outcome(app, run_id, project_id, out)
            for f in produced:
                counts[f["severity"]] = counts.get(f["severity"], 0) + 1
                app.db.execute(
                    "INSERT INTO findings(run_id,project_id,rule_id,rule_version,severity,category,title,message,"
                    "record_keys_json,fact_ids_json,values_json,limit_json,clause,clause_source,clause_page,"
                    "suggested_fix,chainage_km,doc_types_json,fingerprint,evidence_hash,created_at,confidence,"
                    "confidence_reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run_id, project_id, f["rule_id"], f["rule_version"], f["severity"], f["category"], f["title"],
                     f["message"], json.dumps(f["record_keys"]), json.dumps(f["fact_ids"]),
                     json.dumps(f["values"], default=str), json.dumps(f["limit"], default=str), f["clause"],
                     f["clause_source"], f["clause_page"], f["suggested_fix"], f["chainage_km"],
                     json.dumps(f["doc_types"]), f["fingerprint"], f["evidence_hash"], _now(), f["confidence"],
                     f["confidence_reason"]))
        app.db.execute("UPDATE runs SET finished_at=?, counts_json=? WHERE run_id=?",
                       (_now(), json.dumps(counts), run_id))
        try:
            from .review import carry_over
            carry_over(app, run_id)
        except ImportError:
            pass
        return run_id


def _save_outcome(app: AppDB, run_id: int, project_id: int, o: dict) -> None:
    app.db.execute("INSERT INTO rule_outcomes(run_id,project_id,rule_id,rule_version,status,confidence,reason,checked,"
                   "skipped,findings) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (run_id, project_id, o["rule_id"], o["rule_version"], o["status"], o["confidence"], o["reason"],
                    o["checked"], o["skipped"], o["findings"]))


def outcomes(app: AppDB, run_id: int | None = None, project_id: int | None = None) -> list[dict]:
    """One row per rule for the run: what it checked, with green / orange / red and the reason."""
    if run_id is None:
        project_id = project_id or (app.current_project() or {}).get("project_id")
        run_id = latest_run(app, project_id) if project_id else None
        if run_id is None:
            return []
    return [dict(r) for r in app.q("SELECT * FROM rule_outcomes WHERE run_id=? ORDER BY rule_id", (run_id,))]


def latest_run(app: AppDB, project_id: int) -> int | None:
    r = app.q("SELECT MAX(run_id) r FROM runs WHERE project_id=? AND finished_at IS NOT NULL", (project_id,))
    return r[0]["r"] if r else None


def _row(f: dict) -> dict:
    for k in ("record_keys", "fact_ids", "values", "limit", "doc_types"):
        f[k] = json.loads(f.pop(f"{k}_json") or "null")
    return f


def findings(app: AppDB, run_id: int | None = None, project_id: int | None = None, **filters) -> list[dict]:
    if run_id is None:
        project_id = project_id or (app.current_project() or {}).get("project_id")
        run_id = latest_run(app, project_id) if project_id else None
        if run_id is None:
            return []
    where, params = ["f.run_id=?"], [run_id]
    for k, v in filters.items():
        if v not in (None, ""):
            where.append(f"f.{k}=?" if k != "status" else "COALESCE(r.status,'open')=?")
            params.append(v)
    rows = app.q("SELECT f.*, COALESCE(r.status,'open') status, r.officer, r.note, r.edited_title, r.edited_message, "
                 "r.edited_severity, r.decided_at FROM findings f LEFT JOIN reviews r ON r.fingerprint=f.fingerprint "
                 "AND r.project_id=f.project_id WHERE " + " AND ".join(where), tuple(params))
    out = [_row(r) for r in rows]
    out.sort(key=lambda f: (SEVERITY_RANK.get(f.get("edited_severity") or f["severity"], 9),
                            f["chainage_km"] if f["chainage_km"] is not None else 1e9, f["rule_id"]))
    return out


def preview_rule(app: AppDB, project_id: int, rule: Rule) -> dict:
    st = Store(app.project(project_id)["package_db"])
    new = {f["fingerprint"]: f for f in evaluate(rule, st, app.get_settings(project_id))}
    old = {f["fingerprint"]: f for f in findings(app, project_id=project_id, rule_id=rule.rule_id)}
    label = lambda f: f"{fmt_ch(f['chainage_km'])} · {f['message'][len(PREFIX):][:110]}"
    return {"before": len(old), "after": len(new),
            "added": [label(new[k]) for k in new if k not in old][:5],
            "removed": [label(old[k]) for k in old if k not in new][:5],
            "added_n": len(set(new) - set(old)), "removed_n": len(set(old) - set(new))}
