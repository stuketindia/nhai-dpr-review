import pytest
from collections import Counter
from conftest import find
from rulehelp import SETTINGS, add, rule, store
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_tables import parse_junction_counts, parse_junctions
from dpr_ingest.verify import VerifyContext


def recs(facts, rtype="junction"):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return list(out.values())


def verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification != V.verified]
    assert not bad, bad[:5]


@pytest.fixture(scope="module")
def schb(sample):
    fi = inspect(find(sample, "Schedule B*.pdf"))
    return fi, parse_junctions(fi)


@pytest.fixture(scope="module")
def mr(sample):
    fi = inspect(find(sample, "*Main Report*.pdf"))
    return fi, parse_junctions(fi)


def test_schedule_b_junctions(schb):
    fi, facts = schb
    rows = recs(facts)
    cats = Counter(r["category"].value_norm for r in rows)
    assert cats["major"] == 3 and cats["minor"] == 26 and cats["grade_separated"] >= 10
    first = min((r for r in rows if r["category"].value_norm == "major"), key=lambda r: r["ch_km"].value_norm)
    assert (first["ch_km"].value_norm, first["jtype"].value_norm) == (118.0, "X")
    assert all(r["ch_km"].chainage_system.value == "design" for r in rows)
    verified(facts, fi)


def test_main_report_junctions(mr):
    fi, facts = mr
    rows = recs(facts)
    cats = Counter(r["category"].value_norm for r in rows)
    assert cats["major"] == 3 and cats["minor"] == 25 and cats["grade_separated"] >= 10
    assert {r["jtype"].value_norm for r in rows} <= {"T", "X", "Y"}  # 'T- Junction', 'Cross Junction' normalised
    verified(facts, fi)


def test_main_report_junction_counts(mr):
    fi, rows = mr
    facts = parse_junction_counts(fi)
    by = {r["category"].value_norm: r for r in recs(facts, "junction_count")}
    assert by["major"]["stated"].value_norm == 3 and by["major"]["listed"].value_norm == 3
    assert by["major"]["diff"].value_norm == 0
    assert by["minor"]["stated"].value_norm == 49 and by["minor"]["listed"].value_norm == 25
    verified(rows + facts, fi)  # the counts are derived from the junction rows


def test_junctions_linked(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import CHECKS
    st = store(tmp_path)
    add(st, "schedule_b", "b:JN#1", "junction", ch_km=121.325, jtype="T", category="grade_separated")
    add(st, "schedule_b", "b:JN#2", "junction", ch_km=169.03, jtype="T", category="minor")
    add(st, "main_report", "m:JN#1", "junction", ch_km=121.35, jtype="T", category="grade_separated")
    add(st, "main_report", "m:JN#2", "junction", ch_km=169.03, jtype="Y", category="minor")
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type="presence", category="Cross-document", table="junctions", target_doc="main_report",
             link_type="junction", conditions=[{"field": "doc_type", "op": "=", "value": "schedule_b"}])
    assert [h.record_keys[0] for h in CHECKS[r.check_type](r, st, SETTINGS)] == ["b:JN#2"]  # T vs Y
