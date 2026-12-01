"""Batch 7: project length from each document's stated range and from the TCS schedule."""
from conftest import find

from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.verify import VerifyContext


def test_range_lengths_from_each_document(sample):
    from dpr_ingest.pipeline import verify_all
    from dpr_ingest.project_limits import limit_facts, range_lengths
    fis = [inspect(find(sample, p)) for p in ("*Main Report*.pdf", "PATSC PPT*.pptx", "Schedule A*.pdf")]
    ctx = VerifyContext(paths={fi.file_id: fi.path for fi in fis})
    raw = [f for fi in fis for f in limit_facts(fi)]
    out = [f for f in verify_all(raw + range_lengths(raw), ctx) if f.record_type == "project_length"]
    lengths = {f.record_key.split(":")[0]: f.value_norm for f in out if f.field == "length_km"}
    assert lengths == {"main_report": 56.23, "presentation": 56.23, "schedule_a": 56.23}   # 172+900 - 116+670
    assert all(f.verification == V.verified for f in out)


def test_tcs_schedule_covers_the_design_length(sample):
    from dpr_ingest.parsers.counts import tcs_covered_length
    from dpr_ingest.pipeline import PARSERS, verify_all
    fi = inspect(find(sample, "TCS Schedule*.pdf"))
    facts = PARSERS[fi.doc_type](fi)
    total = [f for f in facts if f.record_type == "project_length" and f.field == "length_km"]
    assert [f.value_norm for f in total] == [56.23]
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    assert all(f.verification == V.verified for f in out if f.record_type == "project_length")
