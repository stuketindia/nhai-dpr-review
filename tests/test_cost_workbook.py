"""Batch 9: what the cost estimate workbook adds beyond batch 5 (checklist K10, B5, F5): structure lists per sheet,
rows from outside the project, the workbook's TCS length.
Spec: docs/superpowers/specs/2026-12-02-full-coverage-design.md"""
import pytest
from conftest import find

from dpr_ingest.inventory import inspect

WB = "Cost Estimate*.xlsx"


@pytest.fixture(scope="module")
def wb_facts(sample):
    from dpr_ingest.parsers.excel_cost import parse_cost_estimate
    from dpr_ingest.pipeline import verify_all
    from dpr_ingest.verify import VerifyContext
    fi = inspect(find(sample, WB))
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    try:
        return verify_all(parse_cost_estimate(fi), ctx)
    finally:
        ctx.close()


def _records(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def test_structure_lists_from_the_workbook(wb_facts):
    """Each structure list sheet is read with its own sheet name in the key; chainages in metres become km."""
    st = _records(wb_facts, "cost_list_item")
    by_sheet = {}
    for k, r in st.items():
        by_sheet.setdefault(r["sheet"].value_norm, []).append(r)
    bridge = by_sheet["Bridge"]
    assert any(r["ch_km"].value_norm == pytest.approx(117.585) and r["structure_type"].value_norm == "MNB"
               for r in bridge)
    counts = {r["kind"].value_norm: r["count"].value_norm for k, r in _records(wb_facts, "feature_count").items()
              if "'Grade Separator'" in k}
    assert counts["vup"] >= 7 and counts["flyover"] == 2
    stale = by_sheet["Minor Bridge"]                       # another project's list: chainages near km 22 to 62
    assert stale and all(r["ch_km"].value_norm < 100 for r in stale)


def test_tcs_schedule_length(wb_facts):
    lens = {r["kind"].value_norm: r for r in _records(wb_facts, "project_length").values()}
    assert lens["design"]["length_km"].value_norm == pytest.approx(34.723)


# ---------------------------------------------------------------- the rules on the whole package

@pytest.fixture(scope="module")
def ran_cost(package_db, tmp_path_factory):
    from dpr_ingest.rules.appdb import AppDB
    from dpr_ingest.rules.engine import run_rules
    from dpr_ingest.rules.model import load_catalogue
    app = AppDB(tmp_path_factory.mktemp("app") / "app.db")
    app.seed_rules(load_catalogue())
    pid = app.add_project("NH-753B", package_db.parent, package_db)
    return app, run_rules(app, pid, triggered_by="test")


def _of(ran, rule_id):
    from dpr_ingest.rules.engine import findings
    app, run_id = ran
    return [f for f in findings(app, run_id=run_id) if f["rule_id"] == rule_id]


def _outcome(ran, rule_id):
    from dpr_ingest.rules.engine import outcomes
    app, run_id = ran
    return next(o for o in outcomes(app, run_id=run_id) if o["rule_id"] == rule_id)


def test_foreign_chainages_in_the_workbook(ran_cost):
    fs = _of(ran_cost, "COST-FOREIGN-CHAINAGE")
    sheets = " | ".join(f["message"] for f in fs)
    for s in ("Minor Bridge", "Major Bridge", "Summary Str."):
        assert s in sheets
    assert "'Bridge'" not in sheets and "'Culvert'" not in sheets


def test_workbook_tcs_length_against_the_main_report(ran_cost):
    fs = _of(ran_cost, "LEN-CE")
    assert fs and "34.723" in fs[0]["message"]
