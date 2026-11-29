import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.parsers.pdf_tables import parse_range_tables


@pytest.fixture(scope="module")
def scha(sample):
    fi = inspect(find(sample, "Schedule A*.pdf"))
    return fi, parse_range_tables(fi)


def rows(facts, kind=None):
    out = {}
    for f in facts:
        out.setdefault(f.record_key, {})[f.field] = f
    return [r for r in out.values() if kind is None or (r.get("kind") and r["kind"].value_norm == kind)]


def test_land_use_rows(scha):
    lu = rows(scha[1], "land_use")
    assert len(lu) == 50
    first = min(lu, key=lambda r: r["from_km"].value_norm)
    assert (first["from_km"].value_norm, first["to_km"].value_norm, first["length_m"].value_norm) == (118.745, 121.2, 2455)
    assert first["from_km"].chainage_system.value == "existing"
    assert first["length_diff_m"].value_norm == 0 and first["gap_to_next_m"].value_norm == 0
    built = [r for r in lu if r["land_use"].value_norm == "built-up area"]
    assert len(built) == 14  # rows 2,4,8,10,14,16,21,28,34,36,40,42,44,50


def test_built_up_locations(scha):
    loc = rows(scha[1], "built_up_location")
    names = " ".join(r["description"].value_norm for r in loc)
    assert len(loc) == 14 and "Sagbara" in names and "Netrang" in names


def test_utility_lengths_converted_from_km(scha):
    ut = [r for r in rows(scha[1], "utility") if "length_m" in r]
    assert ut, "utility rows with a length"
    r = next(r for r in ut if r["from_km"].value_norm == 141.3)
    assert r["length_m"].value_raw == "3.0" and r["length_m"].value_norm == 3000 and r["length_m"].unit == "m"
    assert r["length_diff_m"].value_norm == 0
