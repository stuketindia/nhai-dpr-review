"""Every rule reports what it could check: green (all), orange (partly), red (could not check, and why)."""
from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.rules.checks import CHECKS
from dpr_ingest.rules.outcome import outcome

R = dict(table="h_curves", field="radius_m", op=">=", limit=250)


def out(r, st):
    st.build_flat_tables()
    hits = CHECKS[r.check_type](r, st, SETTINGS)
    return hits, outcome(r, st, SETTINGS, n_findings=len(hits))


def test_all_checked_passed_green(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=400.0, start_km=120.0)
    add(st, "curve_report", "c:HC#2", "h_curve", radius_m=500.0, start_km=121.0)
    _, o = out(rule(**R), st)
    assert (o["status"], o["confidence"], o["checked"], o["skipped"]) == ("passed", "green", 2, 0)
    assert "2" in o["reason"]


def test_issues_found_still_green_coverage(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=230.0, start_km=120.0)
    hits, o = out(rule(**R), st)
    assert len(hits) == 1 and (o["status"], o["confidence"]) == ("issues", "green")


def test_document_missing_from_package_red(tmp_path):
    st = store(tmp_path)
    _, o = out(rule(**R), st)
    assert (o["status"], o["confidence"], o["checked"]) == ("not_checked", "red", 0)
    assert "not in the package" in o["reason"] and "curve report" in o["reason"].lower()


def test_document_present_but_not_recognised_red(tmp_path):
    st = store(tmp_path)
    st.add_file("f1", "/x/curves.xlsx", "curves.xlsx", "curve_report", "abc", 0, 0)
    _, o = out(rule(**R), st)
    assert o["confidence"] == "red" and "curves.xlsx" in o["reason"] and "not recognised" in o["reason"]


def test_partly_checked_orange(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=400.0, start_km=120.0)
    add(st, "curve_report", "c:HC#2", "h_curve", start_km=121.0)  # radius not read
    _, o = out(rule(**R), st)
    assert (o["status"], o["confidence"], o["checked"], o["skipped"]) == ("passed", "orange", 1, 1)
    assert "1 of 2" in o["reason"]


def test_condition_narrows_documents_named(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_a", "a:PIPE@1", "structure", structure_type="Pipe Culvert", ch_km=120.0, total_span_m=0.9)
    r = rule(table="structures", field="total_span_m", op=">=", limit=1.2,
             conditions=[{"field": "doc_type", "op": "=", "value": "schedule_b"}])
    _, o = out(r, st)
    assert o["confidence"] == "red" and "Schedule B" in o["reason"] and "Schedule A" not in o["reason"]


def test_limit_by_without_limit_is_skipped(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:VC#1", "v_curve", type="Sag", k_value=40.0, design_speed_kmph=100.0, pvi_km=120.0)
    add(st, "curve_report", "c:VC#2", "v_curve", type="Sag", k_value=40.0, design_speed_kmph=65.0, pvi_km=121.0)
    r = rule(table="v_curves", field="k_value", op=">=", limit_by={"field": "design_speed_kmph", "map": {"100": 41.5}})
    hits, o = out(r, st)
    assert len(hits) == 1 and (o["checked"], o["skipped"], o["confidence"]) == (1, 1, "orange")


def test_presence_target_empty_no_storm(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_b", "b:VUP@1", "structure", structure_type="VUP", ch_km=130.25)
    add(st, "schedule_b", "b:VUP@2", "structure", structure_type="VUP", ch_km=131.3)
    r = rule(check_type="presence", category="Cross-document", table="structures", target_doc="plan_profile",
             link_type="structure", conditions=[{"field": "doc_type", "op": "=", "value": "schedule_b"}])
    hits, o = out(r, st)
    assert hits == [] and o["confidence"] == "red" and "Plan & Profile" in o["reason"]


def test_within_range_without_ranges_no_storm(tmp_path):
    st = store(tmp_path)
    add(st, "plan_profile", "pp:HIP@120", "h_curve", hip_km=120.0, design_speed_kmph=80)
    r = rule(check_type="within_range", table="h_curves", chainage_fields=["hip_km"],
             range_kinds=["speed_deviation"], range_docs=["schedule_d"])
    hits, o = out(r, st)
    assert hits == [] and o["confidence"] == "red" and "Schedule D" in o["reason"]


def test_match_counts_links(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_b", "b:VUP@1", "structure", structure_type="VUP", ch_km=130.25, total_span_m=20.0)
    add(st, "plan_profile", "pp:VUP@1", "structure", structure_type="VUP", ch_km=130.25)
    st.add_link("structure", "b:VUP@1", "pp:VUP@1", 1.0, 0.0, "chainage", "same chainage")
    r = rule(check_type="match", category="Cross-document", link_type="structure", doc_a="schedule_b",
             doc_b="plan_profile", fields=["total_span_m"], tolerance=0.1)
    _, o = out(r, st)
    assert (o["checked"], o["skipped"], o["confidence"]) == (0, 1, "red")


def test_manual_check_always_red(tmp_path):
    st = store(tmp_path)
    st.add_file("f1", "/x/pav.pdf", "Pavement Design Report.pdf", "pavement_report", "abc", 10, 10)
    r = rule(check_type="manual", category="Pavement", what="design traffic (msa) used for the pavement",
             docs=["pavement_report"])
    hits, o = out(r, st)
    assert hits == [] and (o["status"], o["confidence"]) == ("not_checked", "red")
    assert "Not automated yet" in o["reason"] and "Pavement Design Report.pdf" in o["reason"]


def test_required_document_green(tmp_path):
    st = store(tmp_path)
    _, o = out(rule(check_type="required_document", category="Completeness", doc_types=["schedule_a"]), st)
    assert o["confidence"] == "green" and o["status"] == "issues"


def test_invalid_value_no_facts_red(tmp_path):
    st = store(tmp_path)
    _, o = out(rule(check_type="invalid_value", category="BOQ", doc_types=["cost_estimate"],
                    patterns=["#REF!"]), st)
    assert o["confidence"] == "red" and "cost estimate" in o["reason"].lower()


def test_linked_copies_count_once(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=400.0, e_pct=5.0, start_km=120.0)
    add(st, "plan_profile", "pp:HIP@120", "h_curve", radius_m=400.0, hip_km=120.1)  # drawing prints no e
    st.add_link("h_curve", "c:HC#1", "pp:HIP@120", 1.0, 0.0, "chainage", "same curve")
    _, o = out(rule(table="h_curves", field="e_pct", op="<=", limit=7), st)
    assert (o["checked"], o["skipped"], o["confidence"]) == (1, 0, "green")


def test_flag_without_ranges_keeps_absence_findings(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=230.0, start_km=120.0, end_km=120.2)
    r = rule(check_type="within_range", table="h_curves", chainage_fields=["start_km", "end_km"],
             range_kinds=["widening"], range_docs=[], flag_without_ranges=True)
    hits, o = out(r, st)
    assert len(hits) == 1 and (o["status"], o["confidence"], o["checked"]) == ("issues", "green", 1)


def test_read_document_without_this_kind_is_not_called_unrecognised(tmp_path):
    st = store(tmp_path)
    st.add_file("d", "/x/d.pdf", "Schedule D.pdf", "schedule_d", "abc", 5, 5)
    add(st, "schedule_d", "d:DEV#1", "deviation", sr=1, item="Shoulder")
    add(st, "plan_profile", "pp:HIP@120", "h_curve", hip_km=120.0)
    r = rule(check_type="within_range", table="h_curves", chainage_fields=["hip_km"],
             range_kinds=["speed_deviation"], range_docs=["schedule_d"])
    _, o = out(r, st)
    assert "not recognised" not in o["reason"] and "none of the kind" in o["reason"]


def test_skip_reason_uses_plain_words(tmp_path):
    st = store(tmp_path)
    add(st, "cost_estimate", "cost:A#1", "qty_trace", qty=5.0, sum_diff=0.0)
    add(st, "cost_estimate", "cost:A#2", "qty_trace", qty=5.0)
    _, o = out(rule(category="BOQ", table="qty_traces", field="sum_diff", op="<=", limit=1), st)
    assert "sum_diff" not in o["reason"] and "SUM" in o["reason"]


def test_missing_ok_means_not_applicable(tmp_path):
    st = store(tmp_path)
    add(st, "schedule_a", "a:LU#1", "listed_section", from_km=116.67, to_km=117.0, kind="land_use", gap_to_next_m=0.0)
    add(st, "schedule_a", "a:LU#2", "listed_section", from_km=117.0, to_km=118.0, kind="land_use")  # the last one
    _, o = out(rule(table="listed_sections", field="gap_to_next_m", op="<=", limit=1, missing_ok=True), st)
    assert (o["checked"], o["skipped"], o["confidence"]) == (1, 0, "green")


def test_same_field_name_worded_per_table(tmp_path):
    from dpr_ingest.rules.outcome import words
    assert "SUM" in words("sum_diff", "qty_traces") and "PCU" in words("sum_diff", "pcu_years")
