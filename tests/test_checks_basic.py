from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.models import Verification
from dpr_ingest.rules.checks import CHECKS
from dpr_ingest.rules.model import CheckType


def run(r, st):
    st.build_flat_tables()
    return CHECKS[r.check_type](r, st, SETTINGS)


def test_threshold_min(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=230.0, start_km=138.7)
    add(st, "curve_report", "c:HC#2", "h_curve", radius_m=250.0, start_km=139.0)
    add(st, "curve_report", "c:HC#3", "h_curve", radius_m=249.96, start_km=140.0)
    hits = run(rule(table="h_curves", field="radius_m", op=">=", limit=250), st)
    assert [h.record_keys for h in hits] == [["c:HC#1"], ["c:HC#3"]]
    assert hits[0].values["value"] == 230.0 and hits[0].limit == 250 and hits[0].chainage_km == 138.7
    assert len(hits[0].fact_ids) >= 1
    hits = run(rule(table="h_curves", field="radius_m", op=">=", limit=250, tolerance=0.05), st)
    assert [h.record_keys for h in hits] == [["c:HC#1"]]


def test_threshold_conditions_and_limit_by(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_b", "b:VUP@1", "structure", structure_type="VUP", ch_km=130.0, clearance_m=5.0)
    add(st, "schedule_b", "b:LVUP@2", "structure", structure_type="LVUP", ch_km=131.0, clearance_m=5.0)
    hits = run(rule(table="structures", field="clearance_m", op=">=", limit=5.5,
                    conditions=[{"field": "type", "op": "=", "value": "VUP"}]), st)
    assert [h.record_keys for h in hits] == [["b:VUP@1"]]
    add(st, "curve_report", "c:VC#9", "v_curve", type="Sag", k_value=27.9, design_speed_kmph=80.0, pvi_km=140.0)
    sag = dict(table="v_curves", field="k_value", op=">=", conditions=[{"field": "type", "op": "=", "value": "Sag"}],
               limit_by={"field": "design_speed_kmph", "map": {"80": 27.93}})
    assert len(run(rule(**sag), st)) == 1
    assert run(rule(**sag, tolerance=0.05), st) == []


def test_setting_condition(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=230.0, start_km=138.7)
    r = rule(table="h_curves", field="radius_m", op=">=", limit=250,
             conditions=[{"field": "setting.terrain", "op": "=", "value": "mountainous"}])
    assert run(r, st) == []


def test_threshold_skips_null_and_dq_reports_it(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", reason="unparseable", raw="23O", ver=Verification.needs_check,
        radius_m=None)
    add(st, "curve_report", "c:HC#1", "h_curve", start_km=140.0)
    assert run(rule(table="h_curves", field="radius_m", op=">=", limit=250), st) == []
    dq = run(rule(check_type="invalid_value", category="Data quality", doc_types=[], patterns=[],
                  include_unparseable=True, exclude_patterns=["#REF!"]), st)
    assert len(dq) == 1 and dq[0].values["value_raw"] == "23O"


def test_invalid_value_ref(tmp_path):
    st = store(tmp_path)
    add(st, "cost_estimate", "cost:Abs#1", "boq_item", reason="unparseable", raw="#REF!",
        ver=Verification.needs_check, amount=None)
    add(st, "cost_estimate", "cost:Abs#2", "boq_item", amount=100.0)
    hits = run(rule(check_type="invalid_value", category="BOQ", doc_types=["cost_estimate"], patterns=["#ref!"]), st)
    assert len(hits) == 1 and hits[0].record_keys == ["cost:Abs#1"] and len(hits[0].fact_ids) == 1
    dq = run(rule(check_type="invalid_value", category="Data quality", doc_types=[], patterns=[],
                  include_unparseable=True, exclude_patterns=["#REF!"]), st)
    assert dq == []  # reported once, by the BOQ rule


def test_required_document_missing(tmp_path):
    st = store(tmp_path)
    st.add_file("f1", "x", "Schedule A.pdf", "schedule_a", "h", 1, 1)
    hits = run(rule(check_type="required_document", category="Completeness", doc_types=["schedule_a", "schedule_d"]), st)
    assert [h.values["doc_type"] for h in hits] == ["schedule_d"] and hits[0].fact_ids == []


def test_threshold_float_noise_is_not_a_breach(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:VC#20", "v_curve", grade_in=0.033, pvi_km=123.081)
    assert run(rule(table="v_curves", field="grade_in", op="<=", limit=3.3, scale=100, abs=True), st) == []


def test_confidence_from_evidence(tmp_path):
    from dpr_ingest.models import Method
    from dpr_ingest.rules.engine import assess
    from dpr_ingest.rules.checks import Hit
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=230.0)
    add(st, "main_report", "m:dp#1", "design_param", ver=Verification.needs_check, reason="text_not_in_bbox_near",
        design_speed_kmph=80)
    st.build_flat_tables()
    ids = {r["record_key"]: r["id"] for r in st.query("SELECT id, record_key FROM facts")}
    r = rule(table="h_curves", field="radius_m", op=">=", limit=250)
    assert assess(r, [Hit(record_keys=["c:HC#1"], fact_ids=[ids["c:HC#1"]])], st)[0] == "green"
    lvl, why = assess(r, [Hit(record_keys=["m:dp#1"], fact_ids=[ids["m:dp#1"]])], st)
    assert lvl == "orange" and "check" in why
    st.db.execute("UPDATE facts SET method=? WHERE id=?", (Method.llm_claim.value, ids["c:HC#1"])); st.db.commit()
    lvl, why = assess(r, [Hit(record_keys=["c:HC#1"], fact_ids=[ids["c:HC#1"]])], st)
    assert lvl == "orange" and "AI" in why
