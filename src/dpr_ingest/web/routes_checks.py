"""Checks screen: every rule, what it checked on this package, green / orange / red and why."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse

from ..rules.engine import outcomes

STATUS_TEXT = {"passed": "Checked, no issue", "issues": "Checked, issues found",
               "nothing_to_check": "Nothing to check", "not_checked": "Not checked"}
CONF_TEXT = {"green": "checked fully", "orange": "checked partly", "red": "not checked by the tool"}


def checks_summary(outs: list[dict]) -> dict:
    by = {c: sum(1 for o in outs if o["confidence"] == c) for c in ("green", "orange", "red")}
    return {"total": len(outs), **by, "issues": sum(1 for o in outs if o["status"] == "issues"),
            "manual": sum(1 for o in outs if o["reason"].startswith("Not automated yet"))}


def register(web, ctx) -> None:
    @web.get("/checks", response_class=HTMLResponse)
    def checks(request: Request, confidence: str = "", category: str = ""):
        p = ctx.project()
        outs = outcomes(ctx.app, project_id=p["project_id"]) if p else []
        rules = {r.rule_id: r for r in ctx.app.current_rules()}
        rows = []
        for o in outs:
            r = rules.get(o["rule_id"])
            if r is None:
                continue
            rows.append({**o, "title": r.title, "category": r.category, "severity": r.severity,
                         "clause": r.clause, "status_text": STATUS_TEXT.get(o["status"], o["status"])})
        summary = checks_summary(outs)
        cats = sorted({x["category"] for x in rows})
        shown = [x for x in rows if (not confidence or x["confidence"] == confidence)
                 and (not category or x["category"] == category)]
        order = {"red": 0, "orange": 1, "green": 2}
        shown.sort(key=lambda x: (x["category"], order.get(x["confidence"], 3), x["rule_id"]))
        return ctx.page(request, "checks.html", "checks", "Checks", rows=shown, summary=summary, cats=cats,
                        confidence=confidence, category=category, conf_text=CONF_TEXT)
