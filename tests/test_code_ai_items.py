"""Checklist items done with code for the code-plus-AI group: land notification status, drawing presence items."""
from conftest import find

from dpr_ingest.inventory import inspect


def test_land_notification_status_from_the_deck(sample):
    from dpr_ingest.parsers.land_status import parse_la_notifications
    fi = inspect(find(sample, "PATSC PPT*.pptx"))
    got = {f.value_norm: f.value_raw for f in parse_la_notifications(fi) if f.field == "kind"}
    assert got == {"la_3a": "Published on 24.07.2026"}     # 3D, 3G and 3H rows show '-': not stated


def test_drawing_presence_items_on_nh753b(sample):
    from dpr_ingest.parsers.completeness import parse_report_items
    pp = inspect(find(sample, "NH 753B - Plan & Profile.pdf"))
    kinds = {f.value_norm for f in parse_report_items(pp) if f.field == "kind"}
    assert not {"bm_labels", "gts_reference"} & kinds       # only 'DATUM= N 128' (a profile datum level) is printed
    tcs = inspect(find(sample, "NH 753B TCS*.pdf"))
    assert "future_widening" not in {f.value_norm for f in parse_report_items(tcs) if f.field == "kind"}
