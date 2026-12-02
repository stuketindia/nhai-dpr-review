"""Batch 6: structure and facility counts per document (repeats merged), lengths through protected areas, HFL."""
import pytest
from conftest import find

from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.verify import VerifyContext


def counts(facts):
    return {f.record_key.split("#", 1)[1].split("@")[0]: f.value_norm for f in facts
            if f.record_type == "feature_count" and f.field == "count"}


def with_counts(sample, pattern):
    from dpr_ingest.parsers.counts import facility_counts, structure_counts
    from dpr_ingest.pipeline import PARSERS, verify_all
    fi = inspect(find(sample, pattern))
    base = PARSERS[fi.doc_type](fi)
    extra = structure_counts(fi, base) + facility_counts(fi, base)
    out = verify_all(base + extra, VerifyContext(paths={fi.file_id: fi.path}))
    bad = [(f.record_key, f.reason) for f in out if f.record_type == "feature_count" and f.verification != V.verified]
    assert not bad, bad[:3]
    return counts(extra)


def test_schedule_b_counts_merge_repeated_bridges(sample):
    # each major bridge is in the p. 33 summary and in table 7.3.2 (one at 147+960 / 147+970); the existing minor
    # bridge at 150+250 is listed three times: counted once each
    # the two rows captioned 'Canal Syphon' (p. 41, 119+575 and 120+285) are not culverts: 92 box culverts
    assert with_counts(sample, "Schedule B*.pdf") == {"box_culvert": 92, "pipe_culvert": 22, "minor_bridge": 26,
                                                      "major_bridge": 5, "vup": 7, "lvup": 12, "pup": 12}


def test_drawing_counts(sample):
    c = with_counts(sample, "NH 753B - Plan & Profile.pdf")
    assert c["box_culvert"] == 93 and c["lvup"] == 13 and c["minor_bridge"] == 26 and c["major_bridge"] == 5


def test_facility_counts(sample):
    assert with_counts(sample, "Schedule C*.pdf") == {"bus_shelter": 21, "truck_layby": 2, "bus_bay": 7}
    assert with_counts(sample, "Netrang Road Furniture*.pdf") == {"bus_bay": 6, "bus_shelter": 22}


def test_env_lengths_compared_on_the_same_basis(sample):
    from dpr_ingest.parsers.environment import parse_env_lengths
    from dpr_ingest.pipeline import verify_all
    got = {}
    for pat in ("*Main Report*.pdf", "PATSC PPT*.pptx"):
        fi = inspect(find(sample, pat))
        facts = parse_env_lengths(fi)
        assert all(f.verification == V.verified
                   for f in verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))), pat
        rec = {}
        for f in facts:
            rec.setdefault(f.record_key, {})[f.field] = f.value_norm
        got[fi.doc_type.value] = sorted({(r["kind"], r["basis"], r["length_km"]) for r in rec.values()})
    assert got["main_report"] == [("esz", "existing", 20.54), ("reserved_forest", "existing", 9.92),
                                  ("wildlife_sanctuary", "existing", 2.76)]
    # the deck adds 15.67 km on the PROJECT length: a different basis, never compared with 20.54
    assert got["presentation"] == [("esz", "existing", 20.54), ("esz", "project", 15.67),
                                   ("reserved_forest", "existing", 9.92), ("wildlife_sanctuary", "existing", 2.76)]


def test_env_links_need_the_same_basis(tmp_path):
    from rulehelp import add, store
    from dpr_ingest.link import link_all
    st = store(tmp_path)
    add(st, "main_report", "main_report:ENV#esz.existing", "env_length", kind="esz", basis="existing", length_km=20.54)
    add(st, "presentation", "presentation:ENV#esz.existing", "env_length", kind="esz", basis="existing", length_km=20.54)
    add(st, "presentation", "presentation:ENV#esz.project", "env_length", kind="esz", basis="project", length_km=15.67)
    st.build_flat_tables()
    link_all(st)
    pairs = {tuple(sorted((r["key_a"], r["key_b"]))) for r in st.query("SELECT * FROM links WHERE record_type='env_length'")}
    assert pairs == {("main_report:ENV#esz.existing", "presentation:ENV#esz.existing")}


def test_no_hfl_in_schedule_b(sample):
    from dpr_ingest.parsers.completeness import parse_report_items
    fi = inspect(find(sample, "Schedule B*.pdf"))
    kinds = {f.value_norm for f in parse_report_items(fi) if f.field == "kind"}
    assert "hfl" not in kinds
