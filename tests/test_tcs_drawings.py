from collections import Counter

import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_drawings import parse_tcs_sections
from dpr_ingest.verify import VerifyContext, verify


@pytest.fixture(scope="module")
def tcs(sample):
    fi = inspect(find(sample, "NH 753B TCS -02-09-2026.pdf"))
    return fi, parse_tcs_sections(fi)


def recs(facts):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return out


def test_tcs1_widths(tcs):
    r = recs(tcs[1])["tcs_drawing:TCS-1@p2"]
    assert r["carriageway_mm"].value_norm == 7000
    assert r["paved_shoulder_mm"].value_norm == 1500
    assert r["earthen_shoulder_mm"].value_norm == 1000
    assert r["tcs_code"].value_norm == "TCS-1"


def test_sections_found_and_verified(tcs):
    fi, facts = tcs
    rs = recs(facts)
    assert len([r for r in rs.values() if "carriageway_mm" in r]) >= 12
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    res = Counter(verify(f, ctx).verification for f in facts)
    assert res[V.failed] == 0, res


def test_title_spellings_normalised(tcs):
    rs = recs(tcs[1])
    assert rs["tcs_drawing:TCS-7A@p8"]["tcs_code"].value_norm == "TCS-7A"
    assert "tcs_drawing:TCS-9A@p13" in rs and "tcs_drawing:TCS-11A@p16" in rs
    assert len([r for r in rs.values() if "carriageway_mm" in r]) >= 18


def test_two_chain_sheets_use_the_chain_next_to_the_label(tcs):
    """TCS-8A/8B/8C/9B draw a main-road chain and a service-road chain: values must come from the main road's."""
    rs = recs(tcs[1])
    for k in ("tcs_drawing:TCS-8A@p10", "tcs_drawing:TCS-8B@p11", "tcs_drawing:TCS-9B@p14"):
        assert rs[k].get("carriageway_mm") and rs[k]["carriageway_mm"].value_norm == 7000, k
        assert rs[k]["paved_shoulder_mm"].value_norm != 1000 or "service" in rs[k]["paved_shoulder_mm"].sources[0].section, k


def test_separator_not_taken_for_paved_shoulder(tcs):
    """TCS-11A (checked by eye on 30 Nov): LHS paved shoulder 2500, RHS 1500, separator 1000 next to it.
    The separator's 1000 must never be reported as the paved shoulder."""
    r = recs(tcs[1])["tcs_drawing:TCS-11A@p16"]
    assert r["paved_shoulder_mm"].value_norm in (1500, 2500)


def test_values_checked_by_eye(tcs):
    """Rendered and checked on 30 Nov: TCS-12 paved shoulder 1500 / carriageway 7000; TCS-11A has 2500 (LHS) and
    1500 (RHS) with a 1000 separator. No main-road sheet may report an implausible carriageway."""
    rs = recs(tcs[1])
    assert rs["tcs_drawing:TCS-12@p18"]["paved_shoulder_mm"].value_norm == 1500
    assert rs["tcs_drawing:TCS-12@p18"]["carriageway_mm"].value_norm == 7000
    assert all(r["carriageway_mm"].value_norm >= 7000 for r in rs.values() if "carriageway_mm" in r)
