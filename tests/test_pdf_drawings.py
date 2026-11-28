from collections import Counter

import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_drawings import parse_plan_profile
from dpr_ingest.verify import VerifyContext, verify


@pytest.fixture(scope="module")
def pp(sample):
    fi = inspect(find(sample, "NH 753B - Plan & Profile.pdf"))
    return fi, parse_plan_profile(fi)


def test_pp_page6_curve(pp):
    fi, facts = pp
    c = {f.field: f for f in facts if f.record_key == "plan_profile:HIP@120+927.84"}
    assert c["hip_km"].value_norm == pytest.approx(120.928)
    assert c["radius_m"].value_norm == 360.0
    assert c["design_speed_kmph"].value_norm == 80
    assert c["e_pct"].value_norm == 7.0
    assert c["ls_in_m"].value_norm == 130.0 and c["ls_out_m"].value_norm == 130.0
    assert c["curve_length_m"].value_norm == pytest.approx(54.092)
    assert {f.sources[0].page for f in c.values()} == {6}
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    assert {verify(f, ctx).verification for f in c.values()} == {V.verified}


def test_pp_counts(pp):
    fi, facts = pp
    keys = {f.record_key for f in facts}
    assert len(keys) >= 30
    have = Counter((f.record_key, f.field) for f in facts)
    radius_keys = {k for k, fld in have if fld == "radius_m"}
    assert radius_keys <= {k for k, fld in have if fld == "hip_km"}
    assert not [p for p, n in have.items() if n > 1]


def test_pp_all_verify(pp):
    fi, facts = pp
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    res = Counter(verify(f, ctx).verification for f in facts)
    assert res[V.failed] == 0 and res[V.verified] / len(facts) >= 0.98, res
