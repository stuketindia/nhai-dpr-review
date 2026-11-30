import pytest
from conftest import find
from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.excel_measure import parse_layer_measures
from dpr_ingest.parsers.pdf_drawings import parse_tcs_layers
from dpr_ingest.parsers.pdf_traffic import parse_pavement_design
from dpr_ingest.rules.checks import CHECKS
from dpr_ingest.rules.outcome import outcome
from dpr_ingest.verify import VerifyContext


def recs(facts):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return list(out.values())


def all_verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification != V.verified]
    assert not bad, bad[:5]


def test_all_four_crusts(sample):
    dp = {f.field: f.value_norm for f in parse_pavement_design(inspect(find(sample, "*Pavement Design Report*.pdf")))
          if f.record_type == "design_param"}
    assert (dp["layer_bc_mm"], dp["layer_wmm_mm"], dp["layer_gsb_mm"]) == (40, 250, 200)
    assert (dp["service_layer_bc_mm"], dp["service_layer_wmm_mm"]) == (30, 180)
    assert (dp["rigid_layer_pqc_mm"], dp["rigid_layer_dlc_mm"]) == (300, 150)
    assert (dp["service_rigid_layer_pqc_mm"], dp["service_rigid_layer_dlc_mm"]) == (230, 150)
    assert dp["design_traffic_msa"] == 75  # the main flexible values keep their names


def test_tcs_layer_labels(sample):
    fi = inspect(find(sample, "*TCS*-*.pdf"))
    facts = parse_tcs_layers(fi)
    pairs = {(r["layer"].value_norm, r["thickness_mm"].value_norm) for r in recs(facts)}
    assert {("bc", 40), ("dbm", 50), ("wmm", 250), ("gsb", 200), ("pqc", 230), ("dlc", 150), ("bc", 30)} <= pairs
    all_verified(facts, fi)


@pytest.fixture(scope="module")
def measures(sample):
    fi = inspect(find(sample, "*Cost Estimate*.xlsx"))
    return fi, parse_layer_measures(fi)


def test_layer_measures(measures):
    fi, facts = measures
    rows = recs(facts)
    bc_main = [r for r in rows if r["sheet"].value_norm == "Mes-MCW(RE)" and r["layer"].value_norm == "bc"]
    assert len(bc_main) == 17 and all(r["depth_mm"].value_norm == 40 for r in bc_main)
    assert all(r["design_param"].value_norm == "layer_bc_mm" for r in bc_main)
    sr_bc = [r for r in rows if r["sheet"].value_norm == "Mes-SR(RE)" and r["layer"].value_norm == "bc"]
    assert sr_bc and all(r["design_param"].value_norm == "service_layer_bc_mm" for r in sr_bc)
    assert not [r for r in rows if r["sheet"].value_norm in ("Mes-Misc", "Mes-Toll", "Mes-Junction")]
    gsb13 = [r for r in rows if r["sheet"].value_norm == "Mes-MCW(RE)" and r["line"].value_norm == "TCS-13A"
             and r["layer"].value_norm == "gsb"]
    assert gsb13 and gsb13[0]["depth_mm"].value_norm == 150
    layers = {r["layer"].value_norm for r in rows if r["sheet"].value_norm == "Mes-MCW(RE)"}
    assert {"bc", "dbm", "wmm", "gsb", "dlc", "pqc"} <= layers  # "Dense Graded Bituminous Macadam", "Cement Concrete Pavement"
    all_verified(facts, fi)


def _dp(st, doc, param, value):
    add(st, doc, f"{doc}:DP#{param}", "design_param", **{param: value})


def test_templated_and_any_of_limits(tmp_path):
    st = store(tmp_path)
    _dp(st, "pavement_report", "layer_bc_mm", 40)
    _dp(st, "pavement_report", "service_layer_bc_mm", 30)
    add(st, "cost_estimate", "m#1", "layer_measure", layer="bc", design_param="layer_bc_mm", depth_mm=40.0)
    add(st, "cost_estimate", "m#2", "layer_measure", layer="bc", design_param="service_layer_bc_mm", depth_mm=40.0)
    add(st, "cost_estimate", "m#3", "layer_measure", layer="dbm", design_param="layer_dbm_mm", depth_mm=50.0)
    st.build_flat_tables()
    r = rule(category="Pavement", table="layer_measures", field="depth_mm", op="=", tolerance=0.5,
             limit_from={"param": "{design_param}", "doc": "pavement_report"})
    hits = CHECKS[r.check_type](r, st, SETTINGS)
    assert [(h.record_keys[0], h.limit) for h in hits] == [("m#2", 30)]
    o = outcome(r, st, SETTINGS, n_findings=1)
    assert (o["checked"], o["skipped"], o["confidence"]) == (2, 1, "orange")  # DBM: no designed value declared
    add(st, "tcs_drawing", "t#1", "tcs_layer", layer="bc", thickness_mm=30.0)
    add(st, "tcs_drawing", "t#2", "tcs_layer", layer="bc", thickness_mm=35.0)
    st.build_flat_tables()
    r2 = rule(category="Pavement", table="tcs_layers", field="thickness_mm", op="=", tolerance=0.5,
              limit_from={"param": ["layer_{layer}_mm", "service_layer_{layer}_mm"], "doc": "pavement_report"})
    assert [h.record_keys[0] for h in CHECKS[r2.check_type](r2, st, SETTINGS)] == ["t#2"]
