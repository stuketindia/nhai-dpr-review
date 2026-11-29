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
        if f["rule_id"] == "COMP-DOCS":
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
    near = [f for f in of(app, run_id, "XD-SCHB-DRAW") if "119+192" in f["message"]]
    assert near and "MNB" in near[0]["message"] and "Same item" not in near[0]["message"]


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
    mism = [f for f in of(app, run_id, "XD-SCHB-DRAW") if "119+192" in f["message"]]
    assert mism and "different type" in mism[0]["message"] and "no matching structure" not in mism[0]["message"]
    assert mism[0]["confidence"] == "orange" and "another type" in mism[0]["confidence_reason"]


def test_section_length_only_where_it_means_the_span(ran):
    """Spot-check 30 Nov: 84 of 91 Schedule B 'length' mismatches were both-side totals (exactly 2x the span) and the
    rest utility/barrier lengths; the rule only checks tables whose length column is the chainage span."""
    app, _, run_id = ran
    assert of(app, run_id, "SEC-LENGTH") == []
    assert of(app, run_id, "LANDUSE-GAP") == [] and of(app, run_id, "BUILTUP-LISTED") == []
