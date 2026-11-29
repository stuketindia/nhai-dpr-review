import pytest
from conftest import find
from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_drawings import parse_plan_profile, parse_rf_facilities
from dpr_ingest.verify import VerifyContext


def recs(facts):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return list(out.values())


@pytest.fixture(scope="module")
def rf(sample):
    return inspect(find(sample, "*Road Furniture Drawing*.pdf"))


@pytest.fixture(scope="module")
def rf_fac(rf):
    return parse_rf_facilities(rf)


def test_bus_shelter_labels(rf_fac):
    fac = recs(rf_fac)
    shelters = {(round(r["ch_km"].value_norm, 3), r["side"].value_norm if "side" in r else None)
                for r in fac if r["kind"].value_norm == "bus_shelter"}
    assert {(121.15, "LHS"), (121.44, "RHS"), (126.0, "LHS"), (130.3, "LHS"), (130.3, "RHS")} <= shelters
    assert (124.57, "LHS") in shelters  # written "PROPOSED CH:- 124+570"
    assert (127.74, "RHS") in shelters  # the drawing's side (Schedule C says LHS: a real difference)
    bays = {round(r["ch_km"].value_norm, 3) for r in fac if r["kind"].value_norm == "bus_bay"}
    assert {119.3, 119.28, 142.6} <= bays
    assert all(r["ch_km"].chainage_system.value == "design" for r in fac)  # "PROP. CH." = proposed chainage


def test_rf_facts_verify(rf_fac, rf):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(rf_fac, VerifyContext(paths={rf.file_id: rf.path}))
    assert out and all(f.verification == V.verified for f in out)


def test_rf_curve_labels_read(rf):
    curves = [r for r in recs(parse_plan_profile(rf)) if "hip_km" in r]
    assert len(curves) >= 50 and any(abs(r["hip_km"].value_norm - 117.445) < 1e-9 for r in curves)
    assert all(r["hip_km"].record_key.startswith("road_furniture:") for r in curves)  # never shares keys with P&P


def test_facilities_linked_across_documents(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import CHECKS
    st = store(tmp_path)
    add(st, "schedule_c", "c:FAC#bus_shelter.1", "facility", kind="bus_shelter", ch_km=121.15, side="LHS")
    add(st, "schedule_c", "c:FAC#bus_shelter.2", "facility", kind="bus_shelter", ch_km=124.57, side="LHS")
    add(st, "road_furniture", "rf:FAC#1", "facility", kind="bus_shelter", ch_km=121.15, side="LHS")
    add(st, "road_furniture", "rf:FAC#2", "facility", kind="bus_shelter", ch_km=124.46, side="RHS")
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type="presence", category="Facilities", table="facilities", target_doc="road_furniture",
             link_type="facility", conditions=[{"field": "doc_type", "op": "=", "value": "schedule_c"}])
    hits = CHECKS[r.check_type](r, st, SETTINGS)
    assert [h.record_keys[0] for h in hits] == ["c:FAC#bus_shelter.2"]  # 124+570 LHS: nothing at that place and side
