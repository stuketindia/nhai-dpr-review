import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_traffic import parse_msa_tables, parse_pavement_design, parse_pcu_projection
from dpr_ingest.verify import VerifyContext


def recs(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def no_failures(facts, fi):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification == V.failed]
    assert not bad, bad[:5]
    return out


@pytest.fixture(scope="module")
def trf(sample):
    return inspect(find(sample, "*Traffic Survey Report*.pdf"))


@pytest.fixture(scope="module")
def pav(sample):
    return inspect(find(sample, "*Pavement Design Report*.pdf"))


@pytest.fixture(scope="module")
def trf_msa(trf):
    return parse_msa_tables(trf)


def test_traffic_msa_rows(trf_msa):
    rows = recs(trf_msa, "msa_year")
    years = sorted(r["year"].value_norm for r in rows.values())
    assert years == list(range(2026, 2059))
    by = {r["year"].value_norm: r for r in rows.values()}
    assert by[2047]["cumulative"].value_norm == 67.30 and by[2026]["total"].value_norm == 1.84
    assert "cumulative" not in by[2026]  # "DPR+ Construction Period": no cumulative yet
    # differences explained by the rounding of the printed inputs (VDF, traffic, output) are not errors
    assert all(r["msa_excess"].value_norm <= 1e-9 for r in rows.values())
    assert by[2040]["msa_diff"].value_norm > 0.006  # 2.35 printed vs 2.344: rounding explains it
    assert all(r["total_diff"].value_norm <= 0.026 for r in rows.values())
    assert all(r["cum_diff"].value_norm <= 0.011 for r in rows.values() if "cum_diff" in r)


def test_traffic_msa_params(trf_msa):
    (p,) = recs(trf_msa, "msa_param").values()
    assert p["ldf"].value_norm == 0.75 and p["dir_factor"].value_norm == 0.5
    assert [p[f"vdf_{k}"].value_norm for k in range(1, 6)] == [0.02, 3.84, 7.29, 4.50, 1.50]
    assert p["opening_year"].value_norm == 2028
    assert 4.95 <= p["growth_min_pct"].value_norm <= 5.2


def test_traffic_msa_verifies(trf_msa, trf):
    out = no_failures(trf_msa, trf)
    assert all(f.verification == V.verified for f in out if f.field in ("ldf", "total", "cumulative"))


def test_pcu_projection(trf):
    facts = parse_pcu_projection(trf)
    rows = {r["year"].value_norm: r for r in recs(facts, "pcu_year").values()}
    assert sorted(rows) == list(range(2026, 2059))
    assert rows[2035]["total_pcu"].value_norm == 28138 and rows[2058]["total_pcu"].value_norm == 86589
    assert all(r["sum_diff"].value_norm <= 1 for r in rows.values())
    no_failures(facts, trf)


def test_pavement_design(pav):
    facts = parse_pavement_design(pav)
    dp = {f.field: f for f in facts if f.record_type == "design_param"}
    assert dp["design_life_years"].value_norm == 20
    assert dp["design_traffic_msa"].value_norm == 75 and dp["design_cbr_pct"].value_norm == 10
    assert dp["required_msa"].value_norm == 67.30 and abs(dp["msa_margin"].value_norm - 7.70) < 1e-6
    assert dp["p90_cbr_reported"].value_norm == 4.60 and abs(dp["p90_cbr_computed"].value_norm - 4.64) < 0.01
    assert abs(dp["p90_cbr_diff"].value_norm - 0.04) < 0.01
    out = no_failures(facts, pav)
    assert all(f.verification == V.verified for f in out if f.field in ("design_life_years", "design_traffic_msa"))


def test_pavement_msa_table_also_read(pav):
    rows = recs(parse_msa_tables(pav), "msa_year")
    assert sorted(r["year"].value_norm for r in rows.values())[-1] == 2048


def test_msa_excess_flags_a_real_slip():
    from dpr_ingest.parsers.pdf_traffic import msa_slack
    # 1181 vehicles x VDF 7.29 x 0.75 x 0.5 x 365 / 1e6 = 1.178; printed 1.18 is fine, printed 1.25 is not
    exp = 1181 * 7.29 * 0.75 * 0.5 * 365 / 1e6
    slack = msa_slack(exp, "7.29", "1181", "1.18")
    assert abs(1.18 - exp) <= slack and abs(1.25 - exp) > slack


def test_derived_chains_verify_in_order(pav):
    from dpr_ingest.pipeline import verify_all
    facts = parse_msa_tables(pav) + parse_pavement_design(pav)
    out = {(f.record_key, f.field): f for f in verify_all(facts, VerifyContext(paths={pav.file_id: pav.path}))}
    for fld in ("required_msa", "msa_margin", "p90_cbr_diff"):
        f = out[("pavement_report:DP#flexible_main", fld)]
        assert f.verification == V.verified, (fld, f.reason)  # derived from derived values, all verified
