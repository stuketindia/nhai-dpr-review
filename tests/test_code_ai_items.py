"""Checklist items done with code for the code-plus-AI group: land notification status, drawing presence items."""
import pytest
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


def _verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    from dpr_ingest.verify import VerifyContext
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    try:
        return verify_all(facts, ctx)
    finally:
        ctx.close()


def test_irc37_surface_and_dbm_requirements_on_nh753b(sample):
    """G14: 75 msa needs SMA/GGRB or BC with modified binder (IRC:37 Table 9.1); the report proposes BC and names only
    VG-40, so the surface requirement is not shown as met. VG-40 for DBM at >= 20 msa is stated."""
    from dpr_ingest.parsers.pavement_rules import irc37_requirements
    from dpr_ingest.parsers.pdf_traffic import parse_pavement_design
    fi = inspect(find(sample, "NH 753B - Pavement Design Report.pdf"))
    base = parse_pavement_design(fi)
    got = {f.field: f for f in _verified(base + irc37_requirements(fi, base), fi)}
    assert got["surface_course"].value_norm == "BC" and got["surface_course"].sources[0].page == 37
    assert "modified_binder" not in got
    assert got["irc37_surface_gap"].value_norm == 1
    assert got["irc37_dbm_gap"].value_norm == 0
    for k in ("surface_course", "vg40_binder", "irc37_surface_gap", "irc37_dbm_gap"):
        assert got[k].verification.value == "verified", k


def test_irc37_modified_binder_closes_the_surface_gap(tmp_path):
    import pymupdf

    from dpr_ingest.models import Method, Source
    from dpr_ingest.parsers.pavement_rules import irc37_requirements
    from dpr_ingest.parsers.summary import _fact
    p = tmp_path / "pavement.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Layer Particular Thickness BC Surface course 40 with PMB-40 binder")
    doc.save(p)
    fi = inspect(p)
    msa = _fact("design_param", "x:DP#msa", "design_traffic_msa", "75", 75,
                Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=1), Method.regex)
    got = {f.field: f.value_norm for f in irc37_requirements(fi, [msa])}
    assert got["surface_course"] == "BC" and got["modified_binder"] == "yes"
    assert got["irc37_surface_gap"] == 0 and got["irc37_dbm_gap"] == 0


def test_kmz_chainage_markers_on_nh753b(sample):
    """D13: the alignment KMZ's chainage markers give a length to compare, and markers farther apart on the ground
    than their labels allow."""
    from dpr_ingest.parsers.alignment import parse_kmz_markers
    fi = inspect(find(sample, "NH-753B Alignment R11.kmz"))
    out = _verified(parse_kmz_markers(fi), fi)
    assert all(f.verification.value == "verified" for f in out)
    s = {f.field: f.value_norm for f in out if f.record_type == "kmz_marker_summary"}
    assert s["markers"] == 564 and s["first_km"] == 116.67 and s["last_km"] == 172.898
    assert s["max_excess_m"] == 13.0 and s["worst_pair"].startswith("141+600 to 141+700")
    assert s["ground_km"] == 56.223   # 5 m short of the labels: chords on curves, label offsets cancel
    length = next(f for f in out if f.record_type == "project_length" and f.field == "length_km")
    assert length.value_norm == 56.228


def test_kml_marker_whose_name_does_not_match_fails_verification(sample):
    from dpr_ingest.parsers.alignment import parse_kmz_markers
    fi = inspect(find(sample, "NH-753B Alignment R11.kmz"))
    marker = next(f for f in parse_kmz_markers(fi) if f.record_type == "kmz_marker")
    bad = marker.model_copy(update={"value_raw": "999+999"})
    assert _verified([bad], fi)[0].verification.value == "failed"


def test_kmz_marker_pairs_carry_ground_distance_and_excess(sample):
    from dpr_ingest.parsers.alignment import parse_kmz_markers
    fi = inspect(find(sample, "NH-753B Alignment R11.kmz"))
    out = _verified(parse_kmz_markers(fi), fi)
    pairs = {}
    for f in out:
        if f.record_type == "kmz_marker_pair":
            assert f.verification.value == "verified"
            pairs.setdefault(f.record_key, {})[f.field] = f.value_norm
    assert len(pairs) == 563
    worst = pairs["alignment:KMZ#141+600..141+700"]
    assert worst["ground_m"] == 113.0 and worst["excess_m"] == 13.0
    assert all(p["ground_m"] - (p["to_km"] - p["from_km"]) * 1000 == pytest.approx(p["excess_m"], abs=0.11)
               for p in pairs.values())


def test_rail_crossing_none_statement_on_nh753b_deck(sample):
    """C10: the deck says there is no railway crossing, so there is no crossing to state a TVU for."""
    from dpr_ingest.parsers.rail_crossings import parse_rail_crossings
    fi = inspect(find(sample, "PATSC PPT*.pptx"))
    out = _verified(parse_rail_crossings(fi), fi)
    rows = {}
    for f in out:
        assert f.verification.value == "verified", (f.field, f.reason)
        rows.setdefault(f.record_key, {})[f.field] = f
    assert len(rows) == 1
    (r,) = rows.values()
    assert r["kind"].value_norm == "none" and r["tvu_stated"].value_norm == 1
    assert r["kind"].sources[0].slide in (14, 39)


def test_rail_crossings_with_and_without_tvu(tmp_path):
    import pymupdf

    from dpr_ingest.parsers.rail_crossings import parse_rail_crossings
    p = tmp_path / "report.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "The road crosses level crossing LC No. 45 at km 120+300 with a TVU of 1,25,000.")
    page.insert_text((72, 100), "Level crossing LC No. 46 at km 130+100 is a manned gate.")
    page.insert_text((72, 128), "TVU counts were not carried out at the second gate.")
    doc.save(p)
    fi = inspect(p)
    rows = {}
    for f in _verified(parse_rail_crossings(fi), fi):
        rows.setdefault(f.record_key.split("#")[1], {})[f.field] = f
    assert set(rows) == {"LC 45", "LC 46"}
    assert rows["LC 45"]["tvu"].value_norm == 125000 and rows["LC 45"]["tvu_stated"].value_norm == 1
    assert "tvu" not in rows["LC 46"] and rows["LC 46"]["tvu_stated"].value_norm == 0
    assert rows["LC 45"]["ch_km"].value_norm == 120.3
    assert all(f.verification.value == "verified" for r in rows.values() for f in r.values())


def test_rob_nil_is_not_a_no_crossing_statement(tmp_path):
    """'ROB = Nil' says no bridge is proposed, not that the road crosses no railway."""
    import pymupdf

    from dpr_ingest.parsers.rail_crossings import parse_rail_crossings
    p = tmp_path / "report.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "8. ROB = Nil")
    doc.save(p)
    assert parse_rail_crossings(inspect(p)) == []


def test_physical_features_on_nh753b_plan_profile(sample):
    """D8: the P&P legend lists electric poles and transformers; no trees, buildings or OFC/pipelines are labelled,
    though the Main Report lists OFC among the utilities in the proposed ROW."""
    from dpr_ingest.parsers.completeness import parse_report_items
    pp = inspect(find(sample, "NH 753B - Plan & Profile.pdf"))
    kinds = {f.value_norm for f in parse_report_items(pp) if f.field == "kind"}
    assert "pp_utilities" in kinds
    assert not {"pp_trees", "pp_buildings", "pp_underground"} & kinds


def test_kml_with_unclosed_placemarks_is_read_in_linear_time(tmp_path):
    """Untrusted KML: many '<Placemark>' openings with no closing tag must not make the reader quadratic."""
    import time

    from dpr_ingest.parsers.alignment import parse_kmz_markers, placemark_names
    p = tmp_path / "bad.kml"
    p.write_text("<kml>" + "<Placemark><Point><coordinates>" * 30000 + "</kml>")
    fi = inspect(p)
    t = time.perf_counter()
    assert parse_kmz_markers(fi) == [] and placemark_names(p) == []
    assert time.perf_counter() - t < 1.0


def test_kmz_points_reads_unclosed_coordinates_in_linear_time(tmp_path):
    import time

    from dpr_ingest.parsers.other import kmz_points
    p = tmp_path / "bad.kml"
    p.write_text("<kml><coordinates>1.0,2.0 3.0,4.0</coordinates>" + "<coordinates>5,6" * 30000 + "</kml>")
    t = time.perf_counter()
    assert kmz_points(inspect(p)) == [(1.0, 2.0), (3.0, 4.0)]
    assert time.perf_counter() - t < 1.0
