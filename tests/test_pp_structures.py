from collections import Counter

import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Method, Verification as V
from dpr_ingest.parsers.pdf_drawings import parse_pp_structures
from dpr_ingest.verify import VerifyContext, verify


@pytest.fixture(scope="module")
def pp(sample):
    fi = inspect(find(sample, "NH 753B - Plan & Profile.pdf"))
    return fi, parse_pp_structures(fi)


def by(facts, key):
    return {f.field: f for f in facts if f.record_key == key}


def test_mnb_117585(pp):
    fi, facts = pp
    r = by(facts, "plan_profile:MNB@117+585")
    assert r["ch_km"].value_norm == pytest.approx(117.585) and r["ch_km"].chainage_system.value == "design"
    assert r["total_span_m"].value_norm == 32.0 and r["structure_type"].value_norm == "MNB"
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    assert {verify(f, ctx).verification for f in r.values() if f.method != Method.derived} == {V.verified}


def test_box_117960_matches_schedule_b_span(pp):
    assert by(pp[1], "plan_profile:BOX_CULVERT@117+960")["total_span_m"].value_norm == 3.0


def test_hpc_is_pipe_culvert(pp):
    r = by(pp[1], "plan_profile:PIPE_CULVERT@117+335")
    assert r["structure_type"].value_norm == "PIPE_CULVERT" and r["total_span_m"].value_norm == 1.2


def test_counts(pp):
    keys = {f.record_key for f in pp[1]}
    assert len(keys) >= 100
    assert not [k for k, n in Counter((f.record_key, f.field) for f in pp[1]).items() if n > 1]
