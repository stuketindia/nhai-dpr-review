"""Batch 4: traffic surveys, VDF, base-year traffic, projection span, design CBR basis, rigid design inputs."""
import pytest
from conftest import find

from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.verify import VerifyContext


def recs(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def verified(facts, *fis):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path for fi in fis}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification != V.verified]
    assert not bad, bad[:5]


@pytest.fixture(scope="module")
def tr(sample):
    return inspect(find(sample, "*Traffic Survey Report*.pdf"))


@pytest.fixture(scope="module")
def pdr(sample):
    return inspect(find(sample, "*Pavement Design Report*.pdf"))


@pytest.fixture(scope="module")
def deck(sample):
    return inspect(find(sample, "PATSC PPT*.pptx"))


@pytest.fixture(scope="module")
def mr(sample):
    return inspect(find(sample, "*Main Report*.pdf"))


# ---- classified counts and axle load surveys ----

def test_traffic_stations(tr):
    from dpr_ingest.parsers.traffic_survey import parse_traffic_stations
    facts = parse_traffic_stations(tr)
    st = {r["chainage_km"].value_norm: r for r in recs(facts, "traffic_station").values()}
    assert set(st) == {172.3, 137.8}
    assert st[172.3]["adt_stated"].value_norm == 9360 and st[137.8]["adt_stated"].value_norm == 13794
    assert st[172.3]["days"].value_norm == 7 and st[137.8]["days"].value_norm == 7
    assert st[172.3]["adt_mean"].value_norm == pytest.approx(65495 / 7)       # 9356.4: the stated 9360 is off
    assert st[137.8]["adt_mean"].value_norm == pytest.approx(96554 / 7)
    assert st[172.3]["adt_diff"].value_norm > 1 and st[137.8]["adt_diff"].value_norm <= 1
    verified(facts, tr)


def test_survey_summary(tr):
    from dpr_ingest.parsers.traffic_survey import parse_traffic_stations, survey_summary
    facts = parse_traffic_stations(tr)
    s = next(iter(recs(survey_summary(tr, facts), "traffic_survey_summary").values()))
    assert s["tvc_stations"].value_norm == 2 and s["tvc_days_min"].value_norm == 7
    assert s["axle_stations"].value_norm == 1 and s["axle_days"].value_norm == 1   # one 24-hour survey
    from dpr_ingest.parsers.traffic_survey import parse_vdf_survey
    verified(facts + parse_vdf_survey(tr) + survey_summary(tr, facts), tr)  # axle stations come from the VDF table


# ---- VDF ----

def vdfs(facts, kind):
    return {r["vclass"].value_norm: r["vdf"].value_norm for r in recs(facts, "vdf").values()
            if r["kind"].value_norm == kind}


def test_vdf_survey_tables_disagree_on_lcv_and_bus(tr, pdr):
    from dpr_ingest.parsers.traffic_survey import parse_vdf_survey
    a, b = parse_vdf_survey(tr), parse_vdf_survey(pdr)
    assert vdfs(a, "survey") == {"lcv": 6.528, "bus": 0.017, "two_axle": 2.009, "three_axle": 2.997, "mav": 7.294}
    assert vdfs(b, "survey") == {"lcv": 0.017, "bus": 6.528, "two_axle": 2.009, "three_axle": 2.997, "mav": 7.294}
    verified(a, tr)
    verified(b, pdr)


def test_vdf_used_in_msa_tables(pdr, tr):
    from dpr_ingest.parsers.traffic_survey import parse_vdf_used
    for fi in (pdr, tr):
        facts = parse_vdf_used(fi)
        assert vdfs(facts, "used") == {"lcv": 0.02, "combined": 3.84, "mav": 7.29, "tractor_trailer": 4.5,
                                           "tractor": 1.5}, fi.name
        verified(facts, fi)


# ---- base-year traffic ----

def test_base_traffic(deck, mr):
    from dpr_ingest.parsers.traffic_survey import parse_base_traffic
    d = recs(parse_base_traffic(deck), "base_traffic")
    assert sorted((r["veh_day"].value_norm, r["pcu_day"].value_norm) for r in d.values()) == [(9356, 6810),
                                                                                             (13796, 18110)]
    m = recs(parse_base_traffic(mr), "base_traffic")
    assert [r["pcu_day"].value_norm for r in m.values()] == [18110]
    verified(parse_base_traffic(deck), deck)
    verified(parse_base_traffic(mr), mr)


# ---- projection span ----

def test_projection_span(tr, pdr):
    from dpr_ingest.parsers.pdf_traffic import parse_msa_tables, parse_pcu_projection
    from dpr_ingest.parsers.traffic_survey import projection_span
    spans = {(r["table"].value_norm): r["span_years"].value_norm
             for r in recs(projection_span(tr, parse_pcu_projection(tr) + parse_msa_tables(tr)), "projection_span").values()}
    assert spans == {"pcu": 32, "msa": 30}                    # TR: 2026-2058; MSA counted from opening 2028
    spans = {(r["table"].value_norm): r["span_years"].value_norm
             for r in recs(projection_span(pdr, parse_msa_tables(pdr)), "projection_span").values()}
    assert spans == {"msa": 20}                               # PDR: opening 2028 to 2048


# ---- design CBR basis and rigid design inputs ----

def test_design_cbr_explained_by_borrow_subgrade(pdr):
    from dpr_ingest.parsers.pdf_traffic import parse_pavement_design
    from dpr_ingest.parsers.traffic_survey import cbr_basis
    base = parse_pavement_design(pdr)
    extra = cbr_basis(pdr, base)
    by_param = {f.field: f.value_norm for f in extra if f.record_type == "design_param"}
    assert by_param["subgrade_top_cbr_pct"] == 10              # 'minimum CBR of 10% ... top of the completed subgrade'
    assert by_param["cbr_basis_excess"] <= 0                   # design 10% is what the borrow subgrade must reach
    # verify what cbr_basis uses and adds (other pavement values depend on the MSA tables, not read here)
    verified([f for f in base if f.field not in ("required_msa", "msa_margin")] + extra, pdr)


def test_rigid_inputs_found(pdr):
    from dpr_ingest.parsers.completeness import parse_report_items
    kinds = {r["kind"].value_norm for r in recs(parse_report_items(pdr), "report_item").values()}
    assert {"rigid_irc58", "rigid_k_value", "rigid_flexural", "rigid_cvpd"} <= kinds


# ---- the in_set check ----

def test_in_set_check(tmp_path):
    from rulehelp import SETTINGS, add, rule, store
    from dpr_ingest.rules.checks import check_in_set
    st = store(tmp_path)
    add(st, "presentation", "presentation:BASE#1", "base_traffic", section="HS-1", veh_day=13796)
    add(st, "presentation", "presentation:BASE#2", "base_traffic", section="HS-2", veh_day=9356)
    add(st, "traffic_report", "traffic_report:STN#172.3", "traffic_station", adt_mean=9356.43)
    add(st, "traffic_report", "traffic_report:STN#137.8", "traffic_station", adt_mean=13793.43)
    st.build_flat_tables()
    r = rule(check_type="in_set", table="base_traffic", field="veh_day", doc="presentation",
             ref_table="traffic_stations", ref_field="adt_mean", ref_doc="traffic_report", tolerance=1)
    hits = check_in_set(r, st, SETTINGS)
    assert [h.values["value"] for h in hits] == [13796]
