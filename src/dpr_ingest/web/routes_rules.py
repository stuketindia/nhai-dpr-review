"""Rules screen: list, edit (reason required), preview impact, history, new-rule wizard, YAML export/import."""
from __future__ import annotations

import math
import re

from fastapi import Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from pydantic import ValidationError

from ..rules.engine import outcomes, preview_rule, run_rules
from ..rules.model import CATEGORIES, OPS, SEVERITIES, CheckType, Rule, flat_columns

NUMBER_KEYS = {"limit", "tolerance", "scale", "tolerance_km", "nearby_km", "min_count"}
BOOL_KEYS = {"abs", "include_unparseable", "group_all", "flag_without_ranges", "missing_ok"}
LIST_KEYS = {"fields", "chainage_fields", "range_kinds", "range_docs", "doc_types", "patterns", "exclude_patterns",
             "docs", "kinds"}
LABELS = {
    "table": "Applies to table", "field": "Field checked", "op": "Must be", "limit": "Limit", "tolerance": "Tolerance",
    "scale": "Multiply value by", "abs": "Use absolute value", "unit": "Unit shown", "link_type": "Linked items",
    "doc_a": "First document", "doc_b": "Second document", "fields": "Fields to compare (comma separated)",
    "target_doc": "Must also appear in", "kind": "Formula", "a": "a", "b": "b", "c": "c (a × b = c, or Σ = total)",
    "total_key_suffix": "Total row key ends with", "chainage_fields": "Chainage fields (comma separated)",
    "range_kinds": "Listed section kinds", "range_docs": "Listed in documents", "tolerance_km": "Tolerance (km)",
    "doc_types": "Document types", "patterns": "Error values", "include_unparseable": "Include unreadable values",
    "exclude_patterns": "Except these values", "group_all": "Report as one finding", "confidence_cap": "Cap confidence at",
    "confidence_note": "Why confidence is capped", "nearby_km": "Look-around distance (km)",
    "flag_without_ranges": "Flag items even when no such sections are listed (absence is the finding)",
    "missing_ok": "A missing value means the rule does not apply (not counted as unchecked)",
    "limit_from": "Limit is a value the DPR declares",
    "what": "What the officer has to check", "docs": "In which documents (comma separated)",
    "doc": "Document to look in (or package)", "kinds": "Required item kinds (comma separated)",
    "min_count": "Minimum number of documents containing each kind",
}
TEMPLATES = {
    "threshold": {"table": "h_curves", "field": "radius_m", "op": ">=", "limit": 0, "tolerance": 0, "unit": "",
                  "conditions": []},
    "match": {"link_type": "structure", "doc_a": "schedule_b", "doc_b": "plan_profile", "fields": ["total_span_m"],
              "tolerance": 0},
    "presence": {"table": "structures", "target_doc": "plan_profile", "link_type": "structure", "conditions": []},
    "formula": {"kind": "row_product", "table": "boq_items", "a": "qty", "b": "rate", "c": "amount", "tolerance": 1},
    "within_range": {"table": "h_curves", "chainage_fields": ["hip_km"], "conditions": [],
                     "range_kinds": ["speed_deviation"], "range_docs": ["schedule_d"], "tolerance_km": 0},
    "invalid_value": {"doc_types": ["cost_estimate"], "patterns": ["#REF!"]},
    "required_document": {"doc_types": ["schedule_a"]},
    "required_item": {"doc": "main_report", "kinds": ["scope"], "min_count": 1},
    "manual": {"what": "", "docs": ["main_report"]},
}
CHECK_HELP = {
    "threshold": "A value must be at least / at most a limit",
    "match": "The same item in two documents must have the same value",
    "presence": "Every item in one document must appear in another",
    "formula": "Arithmetic must hold (a × b = c, or parts add up to the total)",
    "within_range": "An item must lie inside a section listed in another document",
    "invalid_value": "Error values (like #REF!) must not appear",
    "required_document": "A document must be present in the package",
    "required_item": "Required statements or drawing titles must be found in a document or package",
    "manual": "Not automated yet: listed so the officer checks it by hand (always shown red)",
}


def _num(s: str):
    try:
        v = float(s)
        if not math.isfinite(v):
            return v  # kept as-is so validation reports it
        return int(v) if v.is_integer() and "." not in s else v
    except (TypeError, ValueError):
        return s


def _cond_value(s: str):
    s = s.strip()
    if "," in s:
        return [x.strip() for x in s.split(",") if x.strip()]
    return _num(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else s


def params_from_form(form, base: dict) -> dict:
    p = dict(base)
    for key, cur in base.items():
        if key == "conditions":
            continue
        if key == "limit_by":
            field = form.get("p.limit_by.field", (cur or {}).get("field", ""))
            mp = {}
            for part in (form.get("p.limit_by.map") or "").split(","):
                if ":" in part:
                    k, v = part.split(":", 1)
                    mp[k.strip()] = _num(v.strip())
            p[key] = {"field": field, "map": mp}
            continue
        if key == "limit_from":
            raw = (form.get("p.limit_from.param") or "").strip()
            names = [x.strip() for x in raw.split(",") if x.strip()]
            p[key] = {"param": names if len(names) > 1 else (names[0] if names else ""),
                      "doc": (form.get("p.limit_from.doc") or "").strip()}
            continue
        if key == "match_field":
            p[key] = {"row": form.get("p.match_field.row", ""), "range": form.get("p.match_field.range", "")}
            continue
        raw = form.get(f"p.{key}")
        if key in BOOL_KEYS:
            p[key] = raw == "on"
        elif raw is None:
            continue
        elif key in NUMBER_KEYS:
            if raw.strip() == "":
                p[key] = None if key == "limit" else (1 if key == "scale" else 0)  # an empty limit is an error
            else:
                p[key] = _num(raw.strip())
        elif key in LIST_KEYS:
            p[key] = [x.strip() for x in raw.split(",") if x.strip()]
        else:
            p[key] = raw.strip()
    if "conditions" in base or form.getlist("cond_field"):
        conds = []
        for f, op, v in zip(form.getlist("cond_field"), form.getlist("cond_op"), form.getlist("cond_value")):
            if f.strip():
                conds.append({"field": f.strip(), "op": op, "value": _cond_value(v)})
        p["conditions"] = conds
    return p


def rule_from_form(form, base: Rule | None, check_type: str) -> tuple[Rule | None, list[str]]:
    errs = []
    params = params_from_form(form, base.params if base else TEMPLATES.get(check_type, {}))
    try:
        rule = Rule(rule_id=(form.get("rule_id") or (base.rule_id if base else "")).strip().upper(),
                    version=base.version if base else 1, enabled=form.get("enabled") == "on",
                    check_type=check_type, title=form.get("title", "").strip(), category=form.get("category"),
                    severity=form.get("severity"), params=params, clause=form.get("clause", "").strip(),
                    clause_source=form.get("clause_source", "").strip(), clause_page=form.get("clause_page", "").strip(),
                    suggested_fix=form.get("suggested_fix", "").strip(),
                    message_template=form.get("message_template", "").strip())
    except ValidationError as exc:
        return None, [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
    if not rule.title:
        errs.append("title: required")
    errs += rule.validate_params(flat_columns())
    return rule, errs


def register(web, ctx) -> None:
    from .app import templates

    def render(request: Request, sel: Rule | None, errors=None, preview=None, check_type=None, is_new=False,
               draft: Rule | None = None, status: int = 200):
        rules = ctx.app.current_rules()
        cat = request.query_params.get("category", "")
        shown = [r for r in rules if not cat or r.category == cat]
        r = draft or sel
        ct = check_type or (r.check_type.value if r else "threshold")
        p = ctx.project()
        outs = {o["rule_id"]: o for o in outcomes(ctx.app, project_id=p["project_id"])} if p else {}
        return ctx.page(request, "rules.html", "rules", "Rules", rules=shown, outs=outs, all_count=len(rules), sel=sel, r=r,
                        is_new=is_new, check_type=ct, params=(r.params if r else TEMPLATES[ct]), errors=errors or [],
                        preview=preview, history=ctx.app.rule_history(sel.rule_id) if sel else [],
                        cols=flat_columns(), labels=LABELS, categories=CATEGORIES, severities=SEVERITIES, ops=OPS,
                        cat=cat, check_types=[c.value for c in CheckType], check_help=CHECK_HELP)

    @web.get("/rules", response_class=HTMLResponse)
    def rules_list(request: Request):
        return render(request, None)

    @web.get("/rules/export.yaml", response_class=PlainTextResponse)
    def export_yaml():
        return PlainTextResponse(ctx.app.export_yaml(), media_type="application/x-yaml",
                                 headers={"Content-Disposition": "attachment; filename=rules.yaml"})

    @web.post("/rules/import")
    async def import_yaml(request: Request):
        form = await request.form()
        try:
            changed = ctx.app.import_yaml(form.get("yaml", ""), ctx.officer(request), form.get("reason", ""))
        except (ValueError, ValidationError) as exc:
            return RedirectResponse(f"/rules?msg=Import refused: {str(exc)[:120]}", status_code=303)
        p = ctx.project()
        if p and changed:
            run_rules(ctx.app, p["project_id"], f"rules imported by {ctx.officer(request)}")
        return RedirectResponse(f"/rules?msg=Imported. {len(changed)} rule(s) changed.", status_code=303)

    @web.get("/rules/new", response_class=HTMLResponse)
    def new_form(request: Request, type: str = "threshold"):
        ct = type if type in TEMPLATES else "threshold"
        return render(request, None, check_type=ct, is_new=True)

    @web.post("/rules/new", response_class=HTMLResponse)
    async def new_save(request: Request):
        form = await request.form()
        ct = form.get("check_type", "threshold")
        rule, errs = rule_from_form(form, None, ct)
        if rule and rule.rule_id in {r.rule_id for r in ctx.app.current_rules()}:
            errs.append(f"rule_id: {rule.rule_id} already exists")
        if not (form.get("reason") or "").strip():
            errs.append("reason: say why this rule is being added")
        if errs or rule is None:
            return render(request, None, errors=errs, check_type=ct, is_new=True, draft=rule)
        ctx.app.save_rule(rule, ctx.officer(request), form.get("reason"))
        p = ctx.project()
        if p:
            run_rules(ctx.app, p["project_id"], f"rule {rule.rule_id} added by {ctx.officer(request)}")
        return RedirectResponse(f"/rules/{rule.rule_id}?msg=Rule added and findings updated.", status_code=303)

    @web.get("/rules/{rule_id}", response_class=HTMLResponse)
    def edit_form(request: Request, rule_id: str):
        try:
            sel = ctx.app.rule(rule_id)
        except KeyError:
            return HTMLResponse("Unknown rule.", status_code=404)
        return render(request, sel)

    @web.post("/rules/{rule_id}/preview", response_class=HTMLResponse)
    async def preview(request: Request, rule_id: str):
        form = await request.form()
        base = ctx.app.rule(rule_id)
        rule, errs = rule_from_form(form, base, base.check_type.value)
        p = ctx.project()
        pv = preview_rule(ctx.app, p["project_id"], rule) if (rule and not errs and p) else None
        return templates.TemplateResponse(request, "_impact.html", {"pv": pv, "errors": errs})

    @web.post("/rules/{rule_id}/toggle")
    async def toggle(request: Request, rule_id: str):
        form = await request.form()
        rule = ctx.app.rule(rule_id)
        try:
            ctx.app.save_rule(rule.model_copy(update={"enabled": not rule.enabled}), ctx.officer(request),
                              form.get("reason", ""))
        except ValueError as exc:
            return HTMLResponse(str(exc), status_code=400)
        p = ctx.project()
        if p:
            run_rules(ctx.app, p["project_id"], f"rule {rule_id} switched by {ctx.officer(request)}")
        return RedirectResponse(f"/rules?msg={rule_id} switched {'off' if rule.enabled else 'on'}.", status_code=303)

    @web.post("/rules/{rule_id}", response_class=HTMLResponse)
    async def save(request: Request, rule_id: str):
        form = await request.form()
        base = ctx.app.rule(rule_id)
        rule, errs = rule_from_form(form, base, base.check_type.value)
        if not (form.get("reason") or "").strip():
            errs.append("reason: say why this rule is being changed (it is kept in the rule's history)")
        if errs or rule is None:
            return render(request, base, errors=errs, draft=rule)
        rule = rule.model_copy(update={"rule_id": base.rule_id})
        v = ctx.app.save_rule(rule, ctx.officer(request), form.get("reason"))
        p = ctx.project()
        if p:
            run_rules(ctx.app, p["project_id"], f"rule {rule_id} v{v} by {ctx.officer(request)}")
        return RedirectResponse(f"/rules/{rule_id}?msg=Saved as version {v}; findings updated.", status_code=303)
