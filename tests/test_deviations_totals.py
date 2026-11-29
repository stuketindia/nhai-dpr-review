import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_tables import parse_deviation_list, parse_table_totals
from dpr_ingest.verify import VerifyContext


@pytest.fixture(scope="module")
def schd(sample):
    return inspect(find(sample, "Schedule D*.pdf"))


def recs(facts):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return out


def test_deviation_list(schd):
    devs = recs(parse_deviation_list(schd))
    assert len(devs) >= 10
    d1 = devs["schedule_d:DEV#1"]
    assert d1["clause"].value_raw == "2.10" and "Typical Cross Section" in d1["item"].value_raw
    assert any("Shoulder" in d["item"].value_raw for d in devs.values())


def test_printed_total_vs_sum(schd):
    from dpr_ingest.pipeline import verify_all
    facts = parse_table_totals(schd)
    t = [r for r in recs(facts).values() if r["printed_total"].value_norm == 24760]
    assert len(t) == 1
    t = t[0]
    assert t["computed_sum"].value_norm == 24756 and t["diff"].value_norm == 4
    out = verify_all(facts, VerifyContext(paths={schd.file_id: schd.path}))
    assert {f.verification for f in out if f.record_key == t["diff"].record_key} == {V.verified}


def test_deviation_aware_finding(tmp_path):
    from rulehelp import SETTINGS, add, rule, store
    from dpr_ingest.rules.engine import evaluate
    st = store(tmp_path)
    add(st, "curve_report", "c:HC#1", "h_curve", radius_m=230.0, start_km=138.7)
    st.build_flat_tables()
    r = rule(table="h_curves", field="radius_m", op=">=", limit=250, deviation_keywords=["radius"], severity="Critical")
    assert evaluate(r, st, SETTINGS)[0]["severity"] == "Critical"  # nothing declared: stays Critical
    add(st, "schedule_d", "schedule_d:DEV#9", "deviation", sr=9, clause="2.9.4", item="Radius of horizontal curve",
        description="Absolute minimum radius adopted in tribal stretch")
    st.build_flat_tables()
    f = evaluate(r, st, SETTINGS)[0]
    assert f["severity"] == "Advisory" and "Declared as a deviation in Schedule D" in f["message"]
    assert len(f["fact_ids"]) > 1  # the deviation row is cited too


def test_totals_include_rows_from_previous_pages(sample):
    """Schedule A's utility table runs over pages 16-17 with its totals on p17: rows from p16 must be added."""
    fi = inspect(find(sample, "Schedule A*.pdf"))
    t = [r for r in recs(parse_table_totals(fi)).values() if r["printed_total"].value_norm == 19.7]
    assert t and t[0]["computed_sum"].value_norm > 7.8
    assert {s.page for s in t[0]["computed_sum"].sources} >= {16, 17}


def test_continuation_detected_by_serial_numbers(sample):
    """Schedule B service-road table: rows 1-6 on p7, rows 7-8 + TOTAL 6165 on p8, headers worded slightly differently."""
    fi = inspect(find(sample, "Schedule B*.pdf"))
    t = [r for r in recs(parse_table_totals(fi)).values() if r["printed_total"].value_norm == 6165]
    assert t and {s.page for s in t[0]["computed_sum"].sources} >= {7, 8}
    assert t[0]["diff"].value_norm <= 0.5


def test_real_total_slips_pinned(sample):
    """Spot-checked 30 Nov: of 16 printed totals in Schedules A/B/D, exactly two disagree with their rows:
    Schedule D deviation lengths 24,760 printed vs 24,756 (14 rows, one page) and Schedule B pp49-55 lengths
    29,160 printed vs 29,163 (one value per row, Sr 1-259). Both are slips in the DPR itself."""
    bad = {}
    for pat in ("Schedule A*.pdf", "Schedule B*.pdf", "Schedule D*.pdf"):
        for r in recs(parse_table_totals(inspect(find(sample, pat)))).values():
            if r["diff"].value_norm > 0.5:
                bad[r["printed_total"].value_norm] = r["computed_sum"].value_norm
    assert bad == {24760: 24756, 29160: 29163}


def test_subtotals_sum_only_their_own_group(sample):
    from pathlib import Path
    from conftest import find
    from dpr_ingest.inventory import inspect
    from dpr_ingest.parsers.pdf_tables import parse_table_totals
    recs = {}
    for f in parse_table_totals(inspect(find(sample, "Schedule C*.pdf"))):
        recs.setdefault(f.record_key, {})[f.field] = f
    by_printed = {r["printed_total"].value_norm: r for r in recs.values()}
    assert by_printed[529]["computed_sum"].value_norm == 529 and by_printed[529]["diff"].value_norm == 0
    assert by_printed[550]["computed_sum"].value_norm == 550  # Chevron group: 400 + 150 only
    assert all(r["diff"].value_norm == 0 for r in recs.values() if r["printed_total"].value_norm in (487, 454, 61))
