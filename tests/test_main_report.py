import pytest
from conftest import find
from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_traffic import parse_code_citations, parse_main_report_params, parse_pavement_design
from dpr_ingest.rules.checks import CHECKS
from dpr_ingest.rules.outcome import outcome
from dpr_ingest.verify import VerifyContext


def params(facts):
    return {f.field: f for f in facts if f.record_type == "design_param"}


def verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    assert not [f for f in out if f.verification == V.failed]
    return out


@pytest.fixture(scope="module")
def mr(sample):
    return inspect(find(sample, "*Main Report*.pdf"))


def test_main_report_params(mr):
    facts = parse_main_report_params(mr)
    dp = params(facts)
    assert dp["design_speed_min_kmph"].value_norm == 80 and dp["design_speed_max_kmph"].value_norm == 100
    assert dp["design_life_years"].value_norm == 20 and dp["design_traffic_msa"].value_norm == 75
    assert [dp[f"layer_{x}_mm"].value_norm for x in ("bc", "dbm", "wmm", "gsb")] == [40, 50, 250, 200]
    assert len({f.record_key for f in facts}) == len(facts)  # one record per parameter
    out = verified(facts, mr)
    assert all(f.verification == V.verified for f in out)


def test_pavement_report_layers(sample):
    pav = inspect(find(sample, "*Pavement Design Report*.pdf"))
    dp = params(parse_pavement_design(pav))
    assert [dp[f"layer_{x}_mm"].value_norm for x in ("bc", "dbm", "wmm", "gsb")] == [40, 50, 250, 200]


def test_code_citations(mr):
    facts = parse_code_citations(mr)
    cited = {(f.value_norm, g.value_norm) for f in facts if f.field == "code"
             for g in facts if g.field == "edition" and g.record_key == f.record_key}
    assert {("IRC:37", 2018), ("IRC:SP:84", 2019), ("IRC:108", 2015)} <= cited
    verified(facts, mr)


def _dp(st, doc, param, value):
    add(st, doc, f"{doc}:DP#{param}", "design_param", **{param: value})


def test_design_params_linked_and_matched(tmp_path):
    from dpr_ingest.link import link_all
    st = store(tmp_path)
    _dp(st, "main_report", "design_life_years", 20)
    _dp(st, "pavement_report", "design_life_years", 20)
    _dp(st, "main_report", "layer_dbm_mm", 50)
    _dp(st, "pavement_report", "layer_dbm_mm", 60)
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type="match", category="Design standards", link_type="design_param", doc_a="main_report",
             doc_b="pavement_report", fields=["value"], tolerance=0)
    hits = CHECKS[r.check_type](r, st, SETTINGS)
    assert [h.values["a"] for h in hits] == [50] and [h.values["b"] for h in hits] == [60]


def test_limit_from_declared_value(tmp_path):
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", design_speed_kmph=60.0, start_km=120.0)
    add(st, "curve_report", "c:HC#2", "h_curve", design_speed_kmph=100.0, start_km=121.0)
    r = rule(category="Design standards", table="h_curves", field="design_speed_kmph", op=">=",
             limit_from={"param": "design_speed_min_kmph", "doc": "main_report"})
    st.build_flat_tables()
    assert CHECKS[r.check_type](r, st, SETTINGS) == []  # nothing declared: no findings ...
    o = outcome(r, st, SETTINGS, n_findings=0)
    assert o["confidence"] == "red" and "design speed" in o["reason"]  # ... and the check says why
    _dp(st, "main_report", "design_speed_min_kmph", 80)
    st.build_flat_tables()
    hits = CHECKS[r.check_type](r, st, SETTINGS)
    assert [h.record_keys for h in hits] == [["c:HC#1"]] and hits[0].limit == 80


def test_limit_from_validates():
    from dpr_ingest.rules.model import flat_columns
    r = rule(table="h_curves", field="design_speed_kmph", op=">=", limit_from={"param": ""})
    assert any("limit_from" in e for e in r.validate_params(flat_columns()))
