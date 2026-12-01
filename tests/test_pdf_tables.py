from collections import Counter

import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_tables import map_columns, parse_schedule_structures, parse_tcs_schedule_pdf
from dpr_ingest.verify import VerifyContext, verify


@pytest.fixture(scope="module")
def tcs(sample):
    fi = inspect(find(sample, "TCS Schedule*.pdf"))
    return fi, parse_tcs_schedule_pdf(fi)


@pytest.fixture(scope="module")
def schb(sample):
    fi = inspect(find(sample, "Schedule B*.pdf"))
    return fi, parse_schedule_structures(fi)


@pytest.fixture(scope="module")
def scha(sample):
    fi = inspect(find(sample, "Schedule A*.pdf"))
    return fi, parse_schedule_structures(fi)


def by(facts, key):
    return {f.field: f for f in facts if f.record_key == key}


def test_map_columns_handles_broken_words():
    cols = map_columns(["Sr. No.", "Design Chaina ge (Km)", "LHS Roadway Width (m)", "RHS Roadway Width (m)",
                        "Super Structure Provision in Median", "*Clear Span Arrangement (m)",
                        "Minimum Vertical Clearance (m)", "Skew Angle (Degree)", "Remarks"])
    assert cols[1] == ("ch_km", "design") and cols[5][0] == "span_arrangement"
    assert cols[6][0] == "clearance_m" and cols[2][0] == "lhs_width_m" and cols[8][0] == "remarks"
    assert map_columns(["S. No.", "Existing Chainage", "Type of Structure"])[1] == ("ch_km", "existing")


def test_tcs_pdf_first_row(tcs):
    fi, facts = tcs
    r = by(facts, "tcs_pdf:TCS#1")
    assert r["from_km"].value_norm == 116.67 and r["to_km"].value_norm == 117.24
    assert r["length_m"].value_norm == 570 and r["tcs_code"].value_raw == "TCS-1"
    rows = sorted({f.record_key for f in facts}, key=lambda k: int(k.split("#")[1]))
    assert len(rows) >= 28
    get = lambda n, fld: by(facts, f"tcs_pdf:TCS#{n}")[fld].value_norm
    for n in range(1, 6):
        assert get(n + 1, "from_km") == get(n, "to_km")


def test_schedule_b_vups(schb):
    fi, facts = schb
    for ch in ("130+250", "131+300", "134+560"):
        r = by(facts, f"schedule_b:VUP@{ch}")
        assert r["total_span_m"].value_norm == 20.0, ch
        assert r["clearance_m"].value_norm == 5.5
        assert r["ch_km"].chainage_system.value == "design"
        assert "Vehicle Underpass" in r["ch_km"].sources[0].section
        assert r["structure_type"].value_norm == "VUP"


def test_nil_table_yields_no_rows(schb):
    assert not [f for f in schb[1] if f.record_key.startswith("schedule_b:VOP@")]
    assert not [f for f in schb[1] if f.value_raw.strip().lower() == "nil"]


def test_multipage_join_no_header_rows(schb):
    facts = schb[1]
    assert not [f for f in facts if f.value_raw.strip() in {"Sr.", "Sr. No.", "No.", "Design Chainage (Km)"}]
    pairs = Counter((f.record_key, f.field) for f in facts)
    assert not [p for p, n in pairs.items() if n > 1]


def test_split_span_cells_joined(schb):
    # Schedule B p36: span arrangement is spread over cells "1" | "x" | "3.0"
    r = by(schb[1], "schedule_b:CULVERT@117+960")
    assert r["span_arrangement"].value_raw.replace(" ", "") == "1x3.0"
    assert r["total_span_m"].value_norm == 3.0


def test_schedule_a_existing_chainage(scha):
    keys = {f.record_key for f in scha[1]}
    assert any(k.startswith("schedule_a:MJB@162+840") for k in keys)
    ch = [f for f in scha[1] if f.record_key.startswith("schedule_a:MJB@162+840") and f.field == "ch_km"][0]
    assert ch.chainage_system.value == "existing"


def test_all_pdf_table_facts_verify(tcs, schb, scha):
    for fi, facts in (tcs, schb, scha):
        ctx = VerifyContext(paths={fi.file_id: fi.path})
        out = [verify(f, ctx) for f in facts if f.method.value != "derived"]
        res = Counter(v.verification for v in out)
        bad = [(v.record_key, v.field, v.value_raw, v.reason) for v in out if v.verification == V.failed]
        assert res[V.verified] / len(out) >= 0.98, (fi.name, res, bad[:10])
        assert not bad, bad[:10]


def test_heading_derived_type_cites_and_verifies_the_heading(schb):
    fi, facts = schb
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    types = [f for f in facts if f.field == "structure_type"]
    assert types and all(f.sources[0].bbox for f in types)
    assert {verify(f, ctx).verification for f in types} == {V.verified}


def test_existing_chainages_marked_existing_and_never_joined(schb):
    import re
    chs = [f for f in schb[1] if f.field in ("ch_km", "ch_km_alt")]
    for f in chs:
        if "existing" in f.value_raw.lower():
            assert f.chainage_system.value == "existing", f.value_raw
        assert len(re.findall(r"\d{2,3}\+\d{3}", f.value_raw)) <= 1, f.value_raw


def test_min_span_and_count_diameter_format(scha, schb):
    pipes_a = [f for f in scha[1] if f.field == "min_span_m" and ":PIPE_CULVERT@" in f.record_key]
    assert pipes_a and min(f.value_norm for f in pipes_a) == 0.6  # Schedule A writes '1 0.6' (count, diameter)
    vup = {f.field: f for f in schb[1] if f.record_key == "schedule_b:VUP@130+250"}
    assert vup["min_span_m"].value_norm == 20.0


def test_table_caption_gives_the_structure_type(sample):
    """Schedule B p. 40 lists minor bridges under a caption 'Minor Bridge', inside section 7.2.8 (culverts): the
    caption, not the section heading, says what they are."""
    from dpr_ingest.inventory import inspect
    from dpr_ingest.parsers.pdf_tables import parse_schedule_structures
    fi = inspect(find(sample, "Schedule B*.pdf"))
    facts = parse_schedule_structures(fi)
    types = {}
    for f in facts:
        if f.field == "structure_type":
            types[f.record_key] = (f.value_norm, f.value_raw)
    by_type = {}
    for v, _ in types.values():
        by_type[v] = by_type.get(v, 0) + 1
    assert any(k.endswith("@119+192") and v == ("MNB", "Minor Bridge") for k, v in types.items())
    assert by_type.get("MNB", 0) >= 19 and by_type.get("CULVERT", 0) == 92   # 2 'Canal Syphon' rows excluded
    assert not any(k.endswith(("@119+575", "@120+285")) for k in types)
    from dpr_ingest.pipeline import verify_all
    from dpr_ingest.verify import VerifyContext
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    assert not [f for f in out if f.field == "structure_type" and f.verification.value == "failed"]
