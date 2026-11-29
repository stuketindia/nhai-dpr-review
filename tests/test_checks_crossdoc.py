from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.link import link_all
from dpr_ingest.rules.checks import CHECKS


def run(r, st):
    st.build_flat_tables()
    link_all(st)
    return CHECKS[r.check_type](r, st, SETTINGS)


def test_match_tolerance(tmp_path):
    st = store(tmp_path)
    add(st, "plan_profile", "pp:HIP@1", "h_curve", hip_km=120.928, radius_m=360.0, design_speed_kmph=80)
    add(st, "curve_report", "cr:HC#14", "h_curve", start_km=120.768, end_km=121.088, radius_m=365.0, design_speed_kmph=80)
    r = rule(check_type="match", category="Cross-document", link_type="h_curve", doc_a="plan_profile",
             doc_b="curve_report", fields=["radius_m", "design_speed_kmph"], tolerance=0.01)
    hits = run(r, st)
    assert len(hits) == 1 and set(hits[0].record_keys) == {"pp:HIP@1", "cr:HC#14"}
    assert hits[0].values["field"] == "radius_m" and hits[0].values["a"] == 360.0 and hits[0].values["b"] == 365.0
    assert len(hits[0].fact_ids) >= 2


def test_match_equal_within_tolerance(tmp_path):
    st = store(tmp_path)
    add(st, "plan_profile", "pp:HIP@1", "h_curve", hip_km=120.928, radius_m=360.0)
    add(st, "curve_report", "cr:HC#14", "h_curve", start_km=120.768, end_km=121.088, radius_m=360.005)
    r = rule(check_type="match", category="Cross-document", link_type="h_curve", doc_a="plan_profile",
             doc_b="curve_report", fields=["radius_m"], tolerance=0.01)
    assert run(r, st) == []


def test_presence(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_b", "b:VUP@130+250", "structure", structure_type="VUP", ch_km=130.25)
    add(st, "schedule_b", "b:VUP@131+300", "structure", structure_type="VUP", ch_km=131.3)
    add(st, "plan_profile", "pp:VUP@130+250", "structure", structure_type="VUP", ch_km=130.25)
    r = rule(check_type="presence", category="Cross-document", table="structures", target_doc="plan_profile",
             link_type="structure", conditions=[{"field": "doc_type", "op": "=", "value": "schedule_b"}])
    hits = run(r, st)
    assert [h.record_keys for h in hits] == [["b:VUP@131+300"]] and hits[0].chainage_km == 131.3


def test_within_range(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_d", "d:SEC#11.1", "listed_section", from_km=118.92, to_km=123.07, speed_kmph=80,
        kind="speed_deviation")
    add(st, "plan_profile", "pp:HIP@120", "h_curve", hip_km=120.0, design_speed_kmph=80)
    add(st, "plan_profile", "pp:HIP@124", "h_curve", hip_km=124.0, design_speed_kmph=80)
    add(st, "plan_profile", "pp:HIP@121", "h_curve", hip_km=121.0, design_speed_kmph=60)
    r = rule(check_type="within_range", table="h_curves", chainage_fields=["hip_km", "start_km", "end_km"],
             conditions=[{"field": "design_speed_kmph", "op": "<", "value": 100}],
             range_kinds=["speed_deviation"], range_docs=["schedule_d"],
             match_field={"row": "design_speed_kmph", "range": "speed_kmph"})
    keys = sorted(h.record_keys[0] for h in run(r, st))
    assert keys == ["pp:HIP@121", "pp:HIP@124"]  # 124 outside; 121 inside but speed 60 != 80


def test_formula_row_product_and_group_sum(tmp_path):
    st = store(tmp_path)
    add(st, "cost_estimate", "cost:Abs#1", "boq_item", qty=10.0, rate=5.0, amount=49.0)
    add(st, "cost_estimate", "cost:Abs#2", "boq_item", qty=10.0, rate=5.0, amount=50.0)
    hits = run(rule(check_type="formula", category="BOQ", kind="row_product", table="boq_items",
                    a="qty", b="rate", c="amount", tolerance=0.5), st)
    assert [h.record_keys for h in hits] == [["cost:Abs#1"]] and hits[0].values["expected"] == 50.0
    add(st, "cost_estimate", "cost:RECAP (HAM)#1", "cost_summary", amount_inr=3.0)
    add(st, "cost_estimate", "cost:RECAP (HAM)#2", "cost_summary", amount_inr=4.0)
    add(st, "cost_estimate", "cost:RECAP (HAM)#total_civil", "cost_summary", amount_inr=8.0)
    hits = run(rule(check_type="formula", category="BOQ", kind="group_sum", table="cost_summary", c="amount_inr",
                    total_key_suffix="#total_civil", tolerance=0.5), st)
    assert len(hits) == 1 and hits[0].values["expected"] == 7.0 and hits[0].values["total"] == 8.0
    assert len(hits[0].record_keys) == 3


def test_presence_reports_what_is_nearby(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_b", "b:CULVERT@119+192", "structure", structure_type="CULVERT", ch_km=119.192)
    add(st, "plan_profile", "pp:MNB@119+192", "structure", structure_type="MNB", ch_km=119.192)
    r = rule(check_type="presence", category="Cross-document", table="structures", target_doc="plan_profile",
             link_type="structure", conditions=[{"field": "doc_type", "op": "=", "value": "schedule_b"}])
    hits = run(r, st)
    assert len(hits) == 1 and "MNB" in hits[0].values["nearby"] and "pp:MNB@119+192" in hits[0].record_keys


def test_within_range_filters_ranges(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_a", "a:LU#1", "listed_section", from_km=121.2, to_km=121.7, kind="land_use", land_use="built-up area")
    add(st, "schedule_a", "a:LU#2", "listed_section", from_km=121.7, to_km=122.3, kind="land_use", land_use="agriculture")
    add(st, "schedule_a", "a:LOC#1", "listed_section", from_km=121.2, to_km=121.7, kind="built_up_location")
    add(st, "schedule_a", "a:LOC#2", "listed_section", from_km=121.8, to_km=122.0, kind="built_up_location")
    r = rule(check_type="within_range", table="listed_sections", chainage_fields=["from_km", "to_km"],
             conditions=[{"field": "kind", "op": "=", "value": "built_up_location"}],
             range_kinds=["land_use"], range_docs=["schedule_a"],
             range_conditions=[{"field": "land_use", "op": "=", "value": "built-up area"}])
    assert [h.record_keys for h in run(r, st)] == [["a:LOC#2"]]  # inside agriculture, not built-up
