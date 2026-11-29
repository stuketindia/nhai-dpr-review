import pytest
from dpr_ingest.normalize import parse_chainage, parse_quantity, parse_spans, map_structure_type, is_nil
from dpr_ingest.models import StructureType as S


@pytest.mark.parametrize("raw,km", [
    ("130+250", 130.25),
    ("117+295.16m", 117.295),
    (136100, 136.1),
    ("136100", 136.1),
    ("Km 12.450", 12.45),
    ("12.450 km", 12.45),
    ("Ch. 12+450", 12.45),
    ("116+670.00m", 116.67),
    (" 172+900 ", 172.9),
])
def test_chainage_variants(raw, km):
    assert parse_chainage(raw) == pytest.approx(km, abs=1e-9)


@pytest.mark.parametrize("raw", ["abc", "", None, "Nil", "-"])
def test_chainage_unparseable(raw):
    assert parse_chainage(raw) is None


def test_quantity_units():
    assert parse_quantity("300.000m") == (300.0, "m")
    assert parse_quantity("100 km/h") == (100.0, "km/h")
    assert parse_quantity("7.0") == (7.0, None)
    assert parse_quantity("1,23,456.50") == (123456.5, None)
    assert parse_quantity(41599) == (41599.0, None)
    for blank in ("-", "", "Nil", None):
        assert parse_quantity(blank) == (None, None)


def test_spans():
    assert parse_spans("1 x 20") == {"span_count": 1, "spans_m": [20.0], "total_span_m": 20.0}
    s = parse_spans("3 x 10 + 1 x 12.5")
    assert s["span_count"] == 4 and s["total_span_m"] == pytest.approx(42.5)
    assert parse_spans("2x30.0")["total_span_m"] == 60.0
    assert parse_spans("see drawing") is None


def test_structure_vocab():
    assert map_structure_type("Light Vehicle Underpass") == S.LVUP
    assert map_structure_type("Vehicle Underpasses (VUP)") == S.VUP
    assert map_structure_type("2.9.2 Vehicle Underpasses (VUP)") == S.VUP
    assert map_structure_type("Small Vehicle Underpasses (SVUP)") == S.SVUP
    assert map_structure_type("Cattle/ Pedestrian Underpasses (PUP)") == S.PUP
    assert map_structure_type("Minor Bridges") == S.MNB
    assert map_structure_type("MNB") == S.MNB
    assert map_structure_type("Major Bridge") == S.MJB
    assert map_structure_type("Widening of existing box culverts") == S.BOX_CULVERT
    assert map_structure_type("RCC pipe culverts") == S.PIPE_CULVERT
    assert map_structure_type("New culverts (given in table below)") == S.CULVERT
    assert map_structure_type("Hazardous Locations") == S.OTHER


def test_is_nil():
    for v in ("Nil", "NIL", "-", "N.A.", "Deleted", " nil "):
        assert is_nil(v)
    assert not is_nil("130+250")


@pytest.mark.parametrize("raw", ["130+2500", "130+250 to 131+000", "Existing Ch 150+250", 999, "999", "12,450"])
def test_chainage_rejects_ambiguous(raw):
    assert parse_chainage(raw) is None


def test_quantity_rejects_trailing_numbers():
    assert parse_quantity("7.0 + 7.0") == (None, None)  # two values: don't silently keep the first
    assert parse_quantity("12°") == (12.0, "°")


def test_numeric_fields():
    from dpr_ingest.normalize import is_numeric_field
    assert is_numeric_field("ch_km") and is_numeric_field("clearance_m") and is_numeric_field("amount")
    assert not is_numeric_field("span_arrangement") and not is_numeric_field("unit")


def test_spans_with_diameter_symbol():
    assert parse_spans("1X1.2Øm")["total_span_m"] == 1.2
    assert parse_spans("4X8m")["total_span_m"] == 32.0
    assert map_structure_type("HPC") == S.PIPE_CULVERT and map_structure_type("FOB") == S.FOB


def test_spans_refuse_absurd_counts():
    assert parse_spans("99999999 x 10") is None
    assert parse_spans("500 x 1") is None  # more than 200 spans is not a real structure
    assert parse_spans("12 x 30")["span_count"] == 12
