import time

import pytest
from dpr_ingest.rules.engine import findings, preview_rule, run_rules


@pytest.fixture
def ran(app_with_project):
    app, pid = app_with_project
    run_id = run_rules(app, pid, triggered_by="test")
    return app, pid, run_id


def of(app, run_id, rule_id):
    return [f for f in findings(app, run_id=run_id) if f["rule_id"] == rule_id]


def test_radius_findings_merged_across_documents(ran):
    app, pid, run_id = ran
    fs = of(app, run_id, "GEO-R-ABS")
    assert len(fs) == 4
    for f in fs:
        assert {"curve_report", "plan_profile"} <= set(f["doc_types"]) and len(f["fact_ids"]) >= 2
        assert f["message"].startswith("Machine-generated finding — for officer review.")
        assert f["severity"] == "Critical" and f["rule_version"] == 1


def test_curves_agree_no_xd_curve_findings(ran):
    app, _, run_id = ran
    assert of(app, run_id, "XD-CURVE") == []


def test_boq_invalid_found(ran):
    from dpr_ingest.store import Store
    app, pid, run_id = ran
    fs = of(app, run_id, "BOQ-INVALID")
    st = Store(app.project(pid)["package_db"])
    ref_facts = {r["id"] for r in st.query("SELECT id FROM facts WHERE value_raw='#REF!' AND superseded_by IS NULL")}
    covered = {i for f in fs for i in f["fact_ids"]}
    assert len(ref_facts) >= 70 and ref_facts <= covered  # every #REF! cell is cited (#N/A etc. too)
    assert len(fs) == len({tuple(f["record_keys"]) for f in fs})  # one finding per BOQ line


def test_every_finding_has_evidence(ran):
    from dpr_ingest.store import Store
    app, pid, run_id = ran
    st = Store(app.project(pid)["package_db"])
    for f in findings(app, run_id=run_id):
        if app.rule(f["rule_id"]).check_type.value in ("required_document", "required_item"):
            # Missing documents/statements are inventory/search findings, not extracted numeric values.
            continue
        assert f["fact_ids"], f["rule_id"]
        assert all(st.fact(i) for i in f["fact_ids"])


def test_fingerprints_stable_across_runs(ran):
    app, pid, run_id = ran
    a = sorted(f["fingerprint"] for f in findings(app, run_id=run_id))
    b = sorted(f["fingerprint"] for f in findings(app, run_id=run_rules(app, pid, "test")))
    assert a == b and len(a) == len(set(a))


def test_preview_matches_run(ran):
    app, pid, run_id = ran
    r = app.rule("GEO-R-ABS")
    loose = r.model_copy(update={"params": {**r.params, "limit": 230}})
    pv = preview_rule(app, pid, loose)
    assert pv["before"] == 4 and pv["after"] == 0 and len(pv["removed"]) == 4
    app.save_rule(loose, author="T", reason="test")
    run2 = run_rules(app, pid, "test")
    assert of(app, run2, "GEO-R-ABS") == []
    assert app.q("SELECT rules_snapshot_json FROM runs WHERE run_id=?", (run2,))[0]["rules_snapshot_json"].count(
        '"GEO-R-ABS", 2') == 1


def test_run_under_5s(app_with_project):
    app, pid = app_with_project
    t = time.time()
    run_rules(app, pid, "test")
    assert time.time() - t < 5


def test_group_all_rule_gives_one_finding(ran):
    app, _, run_id = ran
    assert len(of(app, run_id, "XD-TCS-COVER")) == 1 and len(of(app, run_id, "XD-TCS-CODE")) == 1
    f = of(app, run_id, "XD-TCS-COVER")[0]
    assert len(f["record_keys"]) > 50 and "segments" in f["message"]


def test_real_findings_pinned(ran):
    """Counts pinned after manual spot-checks on 29 Nov:
    GEO-SPEED-DEV: 126+804 (lies in the gap 126+780..127+110), 132+107 (gap 130+650..138+563),
    150+713 (gap 149+623..152+103) checked against Schedule D Annexure II -> genuine.
    BOQ-ARITH 0 after removing the column-number row; XD-CURVE 0 (drawings agree with curve report)."""
    app, _, run_id = ran
    assert len(of(app, run_id, "GEO-SPEED-DEV")) == 9
    assert of(app, run_id, "BOQ-ARITH") == []
    # 2 Dec: 119+192 used to show as 'CULVERT in Schedule B, MNB on the drawing'. Schedule B p. 40 lists it under the
    # caption 'Minor Bridge'; the parser now reads that caption, so both agree and there is no finding.
    assert not [f for f in of(app, run_id, "XD-SCHB-DRAW") if "119+192" in f["message"]]


# ---- confidence (user request, 30 Nov): green = sure, orange = partly sure, red = not sure ----
def test_confidence_levels_on_real_findings(ran):
    app, _, run_id = ran
    for f in of(app, run_id, "GEO-R-ABS"):
        assert f["confidence"] == "green" and "verified" in f["confidence_reason"]
    assert {f["confidence"] for f in of(app, run_id, "BOQ-INVALID")} == {"green"}  # the cell really says #REF!
    assert {f["confidence"] for f in of(app, run_id, "DQ-UNREAD")} == {"red"}
    assert {f["confidence"] for f in of(app, run_id, "GEO-R-DES")} == {"orange"}  # rule is an interpretation
    absent = [f for f in of(app, run_id, "XD-SCHB-DRAW") if "nothing within" in f["message"]]
    assert absent and all(f["confidence"] == "orange" and "absence" in f["confidence_reason"] for f in absent)
    every = findings(app, run_id=run_id)
    assert all(f["confidence"] in ("green", "orange", "red") and f["confidence_reason"] for f in every)
    assert len(findings(app, run_id=run_id, confidence="red")) == len(of(app, run_id, "DQ-UNREAD"))


def test_type_mismatch_worded_and_not_green(ran):
    app, _, run_id = ran
    mism = [f for f in of(app, run_id, "XD-SCHB-DRAW") if "different type" in f["message"]]
    assert mism and "no matching structure" not in mism[0]["message"]
    assert mism[0]["confidence"] == "orange" and "another type" in mism[0]["confidence_reason"]


def test_section_length_only_where_it_means_the_span(ran):
    """Spot-check 30 Nov: 84 of 91 Schedule B 'length' mismatches were both-side totals (exactly 2x the span) and the
    rest utility/barrier lengths; the rule only checks tables whose length column is the chainage span."""
    app, _, run_id = ran
    assert of(app, run_id, "SEC-LENGTH") == []
    assert of(app, run_id, "LANDUSE-GAP") == [] and of(app, run_id, "BUILTUP-LISTED") == []


def test_every_enabled_rule_has_an_outcome(ran):
    from dpr_ingest.rules.engine import outcomes
    app, _, run_id = ran
    outs = {o["rule_id"]: o for o in outcomes(app, run_id)}
    assert set(outs) == {r.rule_id for r in app.current_rules()}  # switched-off rules are listed too
    off = outs["GEO-VC-MINLEN"]
    assert (off["status"], off["confidence"]) == ("not_checked", "red") and "Switched off" in off["reason"]
    assert all(o["confidence"] in ("green", "orange", "red") and o["reason"] for o in outs.values())
    assert outs["GEO-R-ABS"]["status"] == "issues" and outs["GEO-R-ABS"]["checked"] > 0
    assert outs["COMP-DOCS"]["confidence"] == "green"


def test_crashing_rule_gets_red_outcome(app_with_project, monkeypatch):
    from dpr_ingest.rules import engine
    app, pid = app_with_project
    real = engine.evaluate
    monkeypatch.setattr(engine, "evaluate", lambda r, st, s: (_ for _ in ()).throw(RuntimeError("boom"))
                        if r.rule_id == "GEO-R-ABS" else real(r, st, s))
    run_id = engine.run_rules(app, pid, "test")
    o = {o["rule_id"]: o for o in engine.outcomes(app, run_id)}["GEO-R-ABS"]
    assert (o["status"], o["confidence"]) == ("not_checked", "red") and "boom" in o["reason"]


def test_schedule_c_checks_run(ran):
    from dpr_ingest.rules.engine import outcomes
    app, _, run_id = ran
    o = {x["rule_id"]: x for x in outcomes(app, run_id)}
    assert o["FAC-TRUCK-LAYBY"]["checked"] == 2 and o["FAC-TRUCK-LAYBY"]["status"] == "passed"  # both on drawings
    assert o["FAC-PLANTATION"]["checked"] == 69 and o["FAC-PLANTATION"]["status"] == "passed"
    trees = [f for f in of(app, run_id, "PDF-TOTAL") if "schedule_c" in f["doc_types"]]
    assert len(trees) == 1 and "4,051" in trees[0]["message"].replace("4051", "4,051")


def test_pavement_traffic_checks_run(ran):
    from dpr_ingest.rules.engine import outcomes
    app, _, run_id = ran
    o = {x["rule_id"]: x for x in outcomes(app, run_id)}
    for rid in ("TRF-MSA-YEAR", "TRF-MSA-TOTAL", "TRF-MSA-CUM", "TRF-PCU-TOTAL", "PAV-LDF", "PAV-GROWTH-MIN",
                "PAV-PERIOD", "PAV-MSA", "PAV-CBR-P90"):
        assert (o[rid]["status"], o[rid]["confidence"]) == ("passed", "green"), (rid, o[rid]["reason"])
    cap = of(app, run_id, "TRF-CAPACITY")
    assert len(cap) == 1 and cap[0]["confidence"] == "orange" and "from 2043" in cap[0]["message"]  # 2042: 39,625


def test_main_report_checks_run(ran):
    from dpr_ingest.rules.engine import outcomes
    app, _, run_id = ran
    o = {x["rule_id"]: x for x in outcomes(app, run_id)}
    for rid, n in (("DS-SPEED", 100), ("DS-PAV-MATCH", 6), ("DS-CODES", 4)):
        assert (o[rid]["status"], o[rid]["confidence"], o[rid]["checked"]) == ("passed", "green", n), o[rid]


def test_road_furniture_checks_run(ran):
    from dpr_ingest.rules.engine import outcomes
    app, _, run_id = ran
    o = {x["rule_id"]: x for x in outcomes(app, run_id)}
    assert (o["XD-CURVE-RF"]["status"], o["XD-CURVE-RF"]["confidence"]) == ("passed", "green")
    bus = of(app, run_id, "RF-BUS-SHELTER")
    assert len(bus) == 1 and "127+740" in bus[0]["message"] and bus[0]["confidence"] == "orange"


def test_pavement_layer_checks_run(ran):
    from dpr_ingest.rules.engine import outcomes
    app, _, run_id = ran
    o = {x["rule_id"]: x for x in outcomes(app, run_id)}
    assert (o["PAV-LAYERS"]["status"], o["PAV-LAYERS"]["confidence"]) == ("passed", "green")
    assert o["PAV-LAYERS-BOQ"]["checked"] == 141
    (f,) = of(app, run_id, "PAV-LAYERS-BOQ")
    assert f["confidence"] == "orange" and f["message"].split("— for officer review. ")[1].startswith("31 measured")


def test_junction_checks_run(ran):
    app, _, run_id = ran
    missing = sorted(f["chainage_km"] for f in of(app, run_id, "STR-JUNCTIONS"))
    assert missing == [135.755, 138.255, 145.16, 149.0, 152.8, 172.9]  # 4 absent, 2 of another type
    assert len(of(app, run_id, "MR-JUNCTIONS-SCHB")) == 2
    (c,) = of(app, run_id, "MR-JUNCTION-COUNT")
    assert "49 minor" in c["message"] and "list 25" in c["message"]


def test_underpass_clearances_declared_in_schedule_d_are_advisory(ran):
    """Schedule D Sr 10 declares 'Vertical & Horizontal Clearance at Underpasses' as given in Schedule B: the PUP
    clearance findings stay, lowered to Advisory with the deviation cited for the officer to confirm."""
    app, _, run_id = ran
    pup = of(app, run_id, "STR-PUP-VC")
    assert pup and all(f["severity"] == "Advisory" and "Declared as a deviation in Schedule D (Sr 10" in f["message"]
                       for f in pup)
