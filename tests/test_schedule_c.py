import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.pdf_drawings import parse_pp_features
from dpr_ingest.parsers.pdf_tables import parse_facilities, parse_range_tables
from dpr_ingest.verify import VerifyContext


def recs(facts):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return list(out.values())


def verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    return verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))


@pytest.fixture(scope="module")
def schc(sample):
    return inspect(find(sample, "Schedule C*.pdf"))


def test_truck_laybys_with_design_chainage(schc):
    fac = recs(parse_facilities(schc))
    lay = sorted((r["ch_km"].value_norm, r["side"].value_raw, r["ch_km"].chainage_system.value)
                 for r in fac if r["kind"].value_norm == "truck_layby")
    assert lay == [(141.8, "LHS", "design"), (144.9, "RHS", "design")]


def test_bus_shelters_system_not_guessed(schc):
    bus = [r for r in recs(parse_facilities(schc)) if r["kind"].value_norm == "bus_shelter"]
    assert len(bus) == 21  # 12 on p17 + 9 on p18
    # the header says only "From": the chainage system is not stated, so it is not claimed
    assert all(r["ch_km"].chainage_system is None or r["ch_km"].chainage_system.value == "unknown" for r in bus)


def test_facility_facts_verify(schc):
    out = verified(parse_facilities(schc), schc)
    assert out and not [f for f in out if f.verification == V.failed]
    kinds = [f for f in out if f.field == "kind"]
    assert kinds and all(f.verification == V.verified for f in kinds)  # the heading is cited and found


def test_plantation_rows(schc):
    pl = [r for r in recs(parse_range_tables(schc)) if r["kind"].value_norm == "plantation"]
    assert len(pl) == 69
    first = min(pl, key=lambda r: r["from_km"].value_norm)
    assert (first["from_km"].value_norm, first["to_km"].value_norm, first["length_m"].value_norm) == (116.67, 117.24, 570)
    assert first["length_diff_m"].value_norm == 0


def test_drawing_layby_chainages(sample):
    fi = inspect(find(sample, "NH 753B - Plan & Profile.pdf"))
    feats = parse_pp_features(fi)
    lay = [r for r in recs(feats) if r["kind"].value_norm == "drawing_truck_layby"]
    chs = sorted(round(r["from_km"].value_norm, 2) for r in lay)
    assert any(abs(c - 141.8) <= 0.05 for c in chs) and any(abs(c - 144.95) <= 0.1 for c in chs)
    assert all(116.6 <= c <= 173 for c in chs)  # legend entries get no chainage
    out = verified(feats, fi)
    assert not [f for f in out if f.verification == V.failed]
    assert all(f.verification == V.verified for f in out if f.field == "from_km")
