from dpr_ingest.rules.engine import findings


def form_for(rule, **over):
    """Form fields as the Rules screen posts them for a threshold rule."""
    p = rule.params
    d = {"title": rule.title, "severity": rule.severity, "category": rule.category, "enabled": "on",
         "clause": rule.clause, "clause_source": rule.clause_source, "clause_page": rule.clause_page,
         "suggested_fix": rule.suggested_fix, "message_template": rule.message_template, "reason": "test",
         "p.table": p["table"], "p.field": p["field"], "p.op": p["op"], "p.limit": str(p.get("limit", "")),
         "p.tolerance": str(p.get("tolerance", 0)), "p.unit": p.get("unit", ""),
         "cond_field": [c["field"] for c in p.get("conditions", [])], "cond_op": [c["op"] for c in p.get("conditions", [])],
         "cond_value": [str(c["value"]) for c in p.get("conditions", [])]}
    d.update(over)
    return d


def test_rules_list(dash):
    c, app, _ = dash
    r = c.get("/rules")
    assert r.status_code == 200 and "GEO-R-ABS" in r.text and "Table 2.6" in r.text and "250" in r.text


def test_rule_form_rejects_bad_input(dash):
    c, app, _ = dash
    rule = app.rule("GEO-R-ABS")
    for over, msg in (({"p.field": "nope"}, "unknown field"), ({"p.limit": "abc"}, "must be a number"),
                      ({"reason": "  "}, "reason")):
        r = c.post("/rules/GEO-R-ABS", data=form_for(rule, **over))
        assert r.status_code == 200 and msg in r.text, over
    assert app.rule("GEO-R-ABS").version == 1


def test_preview_partial(dash):
    c, app, _ = dash
    r = c.post("/rules/GEO-R-ABS/preview", data=form_for(app.rule("GEO-R-ABS"), **{"p.limit": "230"}))
    assert r.status_code == 200 and "4" in r.text and "0" in r.text and "fewer" in r.text


def test_edit_limit_creates_version_and_reruns(dash):
    c, app, pid = dash
    r = c.post("/rules/GEO-R-ABS", data=form_for(app.rule("GEO-R-ABS"), **{"p.limit": "230", "reason": "trial"}),
               follow_redirects=False)
    assert r.status_code == 303
    assert app.rule("GEO-R-ABS").version == 2 and app.rule("GEO-R-ABS").params["limit"] == 230
    assert [f for f in findings(app, project_id=pid) if f["rule_id"] == "GEO-R-ABS"] == []
    h = c.get("/rules/GEO-R-ABS")
    assert "trial" in h.text and "S. Agrawal" in h.text


def test_toggle_needs_reason(dash):
    c, app, _ = dash
    assert c.post("/rules/GEO-GRADE-RUL/toggle", data={"reason": ""}).status_code == 400
    c.post("/rules/GEO-GRADE-RUL/toggle", data={"reason": "noise"})
    assert app.rule("GEO-GRADE-RUL").enabled is False


def test_new_threshold_rule(dash):
    c, app, pid = dash
    base = app.rule("GEO-R-ABS")
    data = form_for(base, **{"rule_id": "GEO-R-TEST", "p.limit": "300", "title": "Radius below 300 m (test)",
                             "reason": "new rule"})
    data.update({"check_type": "threshold"})
    r = c.post("/rules/new", data=data, follow_redirects=False)
    assert r.status_code == 303
    assert [f for f in findings(app, project_id=pid) if f["rule_id"] == "GEO-R-TEST"]


def test_yaml_export_import(dash):
    c, app, _ = dash
    y = c.get("/rules/export.yaml")
    assert y.status_code == 200 and "GEO-R-ABS" in y.text
    r = c.post("/rules/import", data={"yaml": y.text.replace("limit: 250", "limit: 240", 1), "reason": "bulk"},
               follow_redirects=False)
    assert r.status_code == 303 and app.rule("GEO-R-ABS").params["limit"] == 240


def test_nan_and_empty_limit_refused(dash):
    c, app, _ = dash
    rule = app.rule("GEO-R-ABS")
    for bad in ("nan", "inf", ""):
        r = c.post("/rules/GEO-R-ABS", data=form_for(rule, **{"p.limit": bad}))
        assert r.status_code == 200 and "Not saved" in r.text, bad
    assert app.rule("GEO-R-ABS").version == 1
    y = app.export_yaml().replace("limit: 250", "limit: .nan", 1)
    r = c.post("/rules/import", data={"yaml": y, "reason": "x"}, follow_redirects=False)
    assert app.rule("GEO-R-ABS").params["limit"] == 250
