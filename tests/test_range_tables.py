import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Method, Verification as V
from dpr_ingest.parsers.pdf_tables import parse_range_tables
from dpr_ingest.verify import VerifyContext, verify


def rows(facts):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return out


@pytest.fixture(scope="module")
def schd(sample):
    fi = inspect(find(sample, "Schedule D*.pdf"))
    return fi, parse_range_tables(fi)


@pytest.fixture(scope="module")
def schb(sample):
    fi = inspect(find(sample, "Schedule B*.pdf"))
    return fi, parse_range_tables(fi)


def test_schedule_d_speed_deviation_sections(schd):
    fi, facts = schd
    secs = [r for r in rows(facts).values() if r["kind"].value_norm == "speed_deviation"]
    assert len(secs) == 14  # the 15th table row is "Total Length (m) 24760", not a section
    # rows add up to 24756 m; the DPR's printed total says 24760 m (a real 4 m slip in the DPR, left as found)
    assert sum(r["length_m"].value_norm for r in secs) == 24756
    first = min(secs, key=lambda r: r["from_km"].value_norm)
    assert first["from_km"].value_norm == pytest.approx(118.92) and first["to_km"].value_norm == pytest.approx(123.07)
    assert first["speed_kmph"].value_norm == 80
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    assert {verify(f, ctx).verification for f in facts if f.field in ("from_km", "to_km", "speed_kmph")} == {V.verified}


def test_schedule_b_deficiency_sections(schb):
    secs = [r for r in rows(schb[1]).values() if r["kind"].value_norm == "deficiency"]
    assert len(secs) >= 8
    first = min(secs, key=lambda r: r["from_km"].value_norm)
    assert first["from_km"].value_norm == pytest.approx(124.0) and first["to_km"].value_norm == pytest.approx(124.85)


def test_flat_tables_have_new_columns(tmp_path):
    from dpr_ingest.store import FLAT_TABLES
    assert FLAT_TABLES["listed_sections"][0] == "listed_section"
    for c in ("grade_in", "grade_out", "min_k_stopping"):
        assert c in FLAT_TABLES["v_curves"][1]


def test_min_k_column_read(sample):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    facts = parse_curve_report(inspect(find(sample, "Curve Reports*.xlsx")))
    vc2 = {f.field: f for f in facts if f.record_key == "curve_report:VC#2"}
    assert vc2["min_k_stopping"].value_norm == pytest.approx(73.6)
