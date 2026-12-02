"""Batch 10: the rest of the partly checked items (checklist P2, M8, V2, V5, C1, C5, C13, F1, S3/V7 and the AI parts).
Spec: docs/superpowers/specs/2026-12-02-full-coverage-design.md"""
import pytest
from conftest import find

from dpr_ingest.inventory import inspect


def _verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    from dpr_ingest.verify import VerifyContext
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    try:
        return verify_all(facts, ctx)
    finally:
        ctx.close()


def _records(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


@pytest.mark.parametrize("pattern,group,total", [("PATSC PPT*.pptx", "s12_t1", 291.9575),
                                                 ("NH 753B Draft DPR (Main Report)*.pdf", "p46_t1", 259.9149)])
def test_land_tables_add_up(sample, pattern, group, total):
    """P2: the land table's parts (existing, forest, government, private) add up to its printed total."""
    from dpr_ingest.parsers.project_facts import parse_land
    fi = inspect(find(sample, pattern))
    sums = _records(_verified(parse_land(fi), fi), "land_total")
    r = next(r for k, r in sums.items() if k.endswith(group))
    assert r["printed_ha"].value_norm == pytest.approx(total)
    assert r["diff_ha"].value_norm == pytest.approx(0, abs=1e-3)
    assert r["diff_ha"].verification.value == "verified"


def test_boq_facility_counts_from_the_workbook(sample):
    """M8: a facility priced by number ('7 Nos bus lay bay') in an abstract sheet that the recap uses."""
    from dpr_ingest.parsers.excel_cost import parse_cost_estimate
    fi = inspect(find(sample, "Cost Estimate*.xlsx"))
    counts = {r["kind"].value_norm: r["count"].value_norm for k, r in _records(parse_cost_estimate(fi),
                                                                                "feature_count").items()
              if "@BOQ" in k}
    assert counts == {"bus_bay": 7}       # the toll plaza abstract is not a recap sub-estimate: not counted


def test_boq_lines_without_a_specification_reference(sample):
    """S3, V7: a BOQ line names the MoRTH clause it is measured under."""
    from dpr_ingest.parsers.excel_cost import parse_cost_estimate
    fi = inspect(find(sample, "Cost Estimate*.xlsx"))
    items = _records(parse_cost_estimate(fi), "boq_item")
    stated = {k: r["spec_ref_stated"].value_norm for k, r in items.items() if "spec_ref_stated" in r}
    assert stated["cost:Abs-Junction#1"] == 1                      # '2.5 (II) A'
    assert stated["cost:Abs-Bus Bay#1"] == 0                       # no reference column
    assert 0 < sum(1 for v in stated.values() if v == 0) < len(stated)


def test_junction_type_stated(sample):
    """F1: every junction in the Main Report's list has a type."""
    from dpr_ingest.parsers.pdf_tables import parse_junctions
    fi = inspect(find(sample, "NH 753B Draft DPR (Main Report)*.pdf"))
    js = _records(parse_junctions(fi), "junction")
    assert js and all(r["type_stated"].value_norm == 1 for r in js.values())


def test_traffic_items_on_nh753b(sample):
    """C1, C5: direction-wise counts and axle load results by axle configuration are stated in the Traffic Report."""
    from dpr_ingest.parsers.completeness import parse_report_items
    fi = inspect(find(sample, "NH 753B Traffic Survey Report.pdf"))
    kinds = {f.value_norm for f in parse_report_items(fi) if f.field == "kind"}
    assert {"traffic_direction_wise", "axle_configuration"} <= kinds


def test_urban_cross_section_items_on_nh753b(sample):
    """V5: the urban TCS (sheet 8) labels a 'DRAIN CUM FOOTPATH' and a 'STREET LIGHT'."""
    from dpr_ingest.parsers.completeness import parse_report_items
    fi = inspect(find(sample, "NH 753B TCS*.pdf"))
    got = {}
    for f in parse_report_items(fi):
        if f.field == "kind":
            got[f.value_norm] = f
    assert {"tcs_drain", "tcs_footpath", "tcs_lighting"} <= set(got)
    assert got["tcs_lighting"].sources[0].page == 8


def test_plan_profile_sheet_length_rule_is_on():
    """V2: TOR 10.7(3)(ix) says 'to cover one km in one sheet'; the limit is that one km, with no allowance."""
    from dpr_ingest.rules.model import load_catalogue
    r = {r.rule_id: r for r in load_catalogue()}["PP-KM-PER-SHEET"]
    assert r.enabled and r.params["limit"] == 1.0 and "one km in one sheet" in r.clause


AI_RULES = ["AI-A4", "AI-A5", "AI-A11", "AI-B1", "AI-B4", "AI-B6", "AI-B11", "AI-B12", "AI-C16", "AI-D4", "AI-D11",
            "AI-D12", "AI-E1", "AI-E17", "AI-F1", "AI-G8", "AI-G11", "AI-G24", "AI-G25", "AI-J4", "AI-P4", "AI-R1",
            "AI-S3", "AI-S11", "AI-U5", "AI-V3", "AI-V4"]


def test_batch10_ai_rules():
    from dpr_ingest.models import DocType
    from dpr_ingest.rules.model import load_catalogue
    rules = {r.rule_id: r for r in load_catalogue()}
    docs = {d.value for d in DocType}
    for rid in AI_RULES:
        r = rules[rid]
        assert r.enabled and r.check_type.value == "ai", rid
        p = r.params
        assert p["question"].endswith("?") and p["satisfied_when"] and p["keywords"], rid
        assert set(p["docs"]) <= docs, rid
