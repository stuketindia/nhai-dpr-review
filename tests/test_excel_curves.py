import openpyxl
import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.parsers.excel_util import get_sheet
from dpr_ingest.parsers.excel_curves import parse_curve_report


@pytest.fixture(scope="module")
def facts(sample):
    return parse_curve_report(inspect(find(sample, "Curve Reports*.xlsx")))


def by(facts, key):
    return {f.field: f for f in facts if f.record_key == key}


def test_sheet_lookup_strips_names(sample):
    wb = openpyxl.load_workbook(find(sample, "Curve Reports*.xlsx"), read_only=True)
    assert get_sheet(wb, "HCR Data").title == "HCR Data "


def test_hcr_first_curve(facts):
    c = by(facts, "curve_report:HC#2")
    assert c["radius_m"].value_raw == "8696.348m" and c["radius_m"].value_norm == 8696.348
    assert c["radius_m"].sources[0].cell == "J3" and c["radius_m"].sources[0].sheet == "HCR Data "
    assert c["min_radius_m"].value_norm == 360.0
    assert c["design_speed_kmph"].value_norm == 100.0
    assert c["start_km"].value_norm == pytest.approx(117.295)
    assert c["start_km"].chainage_system.value == "design"
    assert c["curve_length_m"].value_norm == 300.0  # column G is the arc length, not a radius


def test_spiral_curve_spiral_grouped(facts):
    c = by(facts, "curve_report:HC#8")  # rows 8.1 / 8.2 / 8.3
    assert c["radius_m"].value_norm == 301.0 and c["radius_m"].sources[0].cell == "J10"
    assert c["min_radius_m"].value_norm == 230.0
    assert c["ls_in_m"].value_norm == 75.0 and c["ls_in_m"].sources[0].cell == "G9"
    assert c["ls_out_m"].value_norm == 75.0 and c["ls_out_m"].sources[0].cell == "G11"
    assert c["curve_length_m"].value_norm == 43.751
    assert c["start_km"].value_norm == pytest.approx(119.149)
    assert c["end_km"].value_norm == pytest.approx(119.343)
    assert c["design_speed_kmph"].value_norm == 80.0


def test_vcr_first_curve(facts):
    c = by(facts, "curve_report:VC#2")
    assert c["type"].value_raw == "Crest"
    assert c["k_value"].value_norm == 135.0
    assert c["pvi_km"].value_norm == pytest.approx(117.090)


def test_no_line_rows(facts):
    assert not [f for f in facts if f.record_key == "curve_report:HC#1"]  # row 2 is a Line
    assert all(f.record_type in ("h_curve", "v_curve") for f in facts)


def test_bounded_and_counted(facts):
    hc = {f.record_key for f in facts if f.record_type == "h_curve"}
    vc = {f.record_key for f in facts if f.record_type == "v_curve"}
    assert len(hc) == 29 + 71 and 30 <= len(vc) <= 400


def test_all_curve_facts_verify(sample, facts):
    from collections import Counter
    from dpr_ingest.verify import verify, VerifyContext
    fi = inspect(find(sample, "Curve Reports*.xlsx"))
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    res = Counter((v.verification.value, v.reason) for v in (verify(f, ctx) for f in facts))
    assert not [k for k in res if k[0] == "failed"], res


def test_widening_reference_table(sample):
    from dpr_ingest.parsers.excel_curves import parse_widening_ref
    facts = parse_widening_ref(inspect(find(sample, "Curve Reports*.xlsx")))
    rows = {}
    for f in facts:
        rows.setdefault(f.record_key, {})[f.field] = f
    band = {r["band"].value_norm: r for r in rows.values()}
    assert band["101 ≤ R ≤ 300"]["adopted_m"].value_norm == 1.2
    assert band["61 ≤ R ≤ 100"]["adopted_m"].value_norm == 1.8
    assert band["101 ≤ R ≤ 300"]["adopted_m"].sources[0].cell == "B6"
