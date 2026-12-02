"""Batch 3: values confirmed on the local DPR, plus general-layout and honest-outcome tests."""
import re

import pymupdf
import pytest

from conftest import find
from dpr_ingest.inventory import classify, inspect
from dpr_ingest.models import Chunk, DocType, Verification as V
from dpr_ingest.pipeline import verify_all
from dpr_ingest.verify import VerifyContext


EXAMPLES = {
    "name_of_work": ("Name of work: Widening of the project highway", "Name of consultant"),
    "scope": ("The scope of work includes widening the highway.", "A microscope was used."),
    "authority": ("The project is under the jurisdiction of NHAI.", "The report cites NHAI manuals."),
    "plan_provision": ("The project is included in the Annual Plan.", "A widening scheme is proposed."),
    "start_end_chainage": ("Design Chainage km 20+500 to km 61+250", "Chainage 20+500"),
    "districts": ("The project passes through Alpha and Beta districts.", "District office address"),
    "villages": ("Nos. of Villages 12", "Village roads need repairs."),
    "location_map": ("Figure 2.1 Key Plan of the Project Road", "A key decision is pending."),
    "existing_lanes": ("Existing Carriageway Two Lane with Paved Shoulders", "Proposed carriageway four lanes"),
    "existing_pavement_type": ("Existing Pavement Type Flexible Pavement", "Proposed rigid pavement"),
    "existing_row": ("Existing Right of way varies between 20 and 35 m", "Proposed right of way 45 m"),
    "existing_bridges": ("Structures along the Project Highway (Existing) Major Bridges = 01 Nos.",
                         "Proposed Major Bridges = 05 Nos."),
    "level_crossings": ("Rail Crossings along ROW Nil", "Power line crossings are listed."),
    "seismic_zone": ("The highway falls in Seismic Zone III.", "Seismic zone to be determined."),
    "geology": ("Geology: basalt formations occur along the corridor.", "Physiography: rolling terrain."),
    "rainfall": ("Most of the rain fall occurs in the rainy season.", "Rainfall to be investigated."),
    "temperature": ("Average maximum temperature reaches 45 degrees C.", "Temperature measurements required."),
    "wind": ("The design wind speed is 39 m/s.", "Wind data to be collected."),
    "plan_profile": ("PLAN AND PROFILE", "Plan and profile drawings shall be submitted."),
    "cross_sections_50m": ("CROSS SECTIONS AT 50 m INTERVAL", "Typical cross sections"),
    "tcs": ("TYPICAL CROSS SECTIONS", "Typical cross sections shall be submitted."),
    "culvert_gad": ("GENERAL ARRANGEMENT DRAWING OF BOX CULVERT", "TYPE: BOX CULVERT"),
    "bridge_gad": ("GENERAL ARRANGEMENT DRAWING OF MAJOR BRIDGE", "TYPE: MNB"),
    "junction_layout": ("JUNCTION LAYOUT", "ROAD INTERSECTION"),
    "signs_markings": ("ROAD FURNITURE DRAWING", "Road signs and markings shall be provided."),
    "toll_plaza_layout": ("TOLL PLAZA LAYOUT", "Toll plaza proposed at chainage"),
    "bus_bay_layout": ("BUS BAY LAYOUT", "BUS SHELTER (LHS)"),
    "rest_area_layout": ("REST AREA LAYOUT", "Rest areas are required."),
    "drainage_layout": ("DRAINAGE LAYOUT", "PROP. FOOTPATH CUM DRAIN"),
    "irc37_reliability": ("Fatigue life (90% Reliability) of the bituminous layer", "80% reliability for low traffic"),
    "rigid_irc58": ("Rigid pavement is designed as per IRC:58-2015.", "IRC:37-2018 flexible pavement guidelines"),
    "rigid_k_value": ("Modulus of subgrade reaction of subgrade, MPa/m 55", "Modulus of elasticity of steel 200000 MPa"),
    "rigid_flexural": ("28-day Flexural strength of cement concrete, MPa 4.50", "Compressive strength of concrete M-40"),
    "rigid_cvpd": ("Design traffic CVPD 3483 in the design year", "Commercial vehicles were counted at two stations"),
    "hfl": ("HFL 112.450 m at the bridge site", "Bridges shall be high level bridges."),
    "pp_trees": ("EXISTING TREE (GIRTH > 0.3 M)", "STREET LIGHT"),
    "pp_buildings": ("PUCCA BUILDING", "TOLL PLAZA ADMIN BUILDING"),
    "pp_utilities": ("ELECTRIC POLE", "POLE STAR HOTEL"),
    "pp_underground": ("EXISTING OFC LINE", "OFFICE"),
    "bm_labels": ("TBM 12 RL 145.320", "Remarks: bitumen mix"),
    "gts_reference": ("Coordinates are on WGS-84 UTM zone 43", "Ground level at centre line"),
    "future_widening": ("Future widening to six lanes on the median side", "Proposed widening on both sides"),
    "linear_chart": ("LINEAR CHART", "Chart of linear regression"),
    "strip_plan": ("STRIP PLAN", "Strips of bitumen plan"),
    "land_use_map": ("LAND USE MAP", "Land acquisition plan"),
    "la_3a": ("3A Status Published on 24.07.2026", "3A Status -"),
    "la_3d": ("3D notification published on 12.10.2026", "3D Status -"),
    "la_3g": ("3G award declared on 01.11.2026", "3G Status -"),
    "traffic_direction_wise": ("Direction-wise traffic volume at each station", "both directions together"),
    "axle_configuration": ("Actual VDF 2.009 for 2-axle trucks", "2-axle trucks were counted"),
    "tcs_footpath": ("DRAIN CUM FOOTPATH", "FOOTING"),
    "tcs_drain": ("1500 LINED DRAIN", "DRAINAGE TO BE DESIGNED"),
    "tcs_lighting": ("STREET LIGHT", "LIGHT MOTOR VEHICLE"),
    "quality_assurance_plan": ("The Quality Assurance Plan was approved by the Authority", "quality of the aggregates"),
    "inception_report": ("The Inception Report was submitted in March", "inception of the project"),
    "compliance_report": ("Compliance report on the observations of NHAI", "compliance with the standards"),
    "peer_review": ("Peer review of the structures by an independent firm", "review of the peers"),
    "road_inventory": ("Road inventory survey of the existing carriageway", "inventory of materials in stock"),
    "cross_section_interval": ("Cross sections at 25 m interval were plotted", "typical cross sections of the road"),
    "public_consultation": ("Public consultation was held at Dediapada", "consultation with the client"),
    "test_pits": ("Test pits were dug every 500 m", "the pits for borrow"),
    "condition_survey": ("Pavement condition survey shows cracking", "condition of the drains"),
    "roughness_survey": ("Roughness measured with a bump integrator", "rough terrain"),
    "deflection_survey": ("Deflection survey by Benkelman beam", "deflection angle of the curve"),
    "homogeneous_sections": ("Homogeneous sections based on deflection and pavement condition", "MSA for the homogeneous section is given below for pavement design"),
    "overlay_design": ("Overlay design for each homogeneous section", "an overlay of the map"),
    "borrow_areas": ("Borrow areas identified near the alignment", "borrowing from banks"),
    "mass_haul": ("The mass haul diagram is enclosed", "the mass of the vehicle"),
    "lab_tests": ("Soil tested as per IS:2720", "laboratory staff"),
    "water_tests": ("Water tested as per IS 456", "water bodies along the road"),
    "boreholes": ("Boreholes were drilled at each abutment", "bored piles"),
    "irc78_investigation": ("Soil investigation as per IRC:78", "IRC:37 was followed"),
    "hydrology_study": ("Hydrological study of each catchment", "hydrology of the region is flat"),
    "structure_condition": ("Condition survey of existing bridges", "existing bridges are retained"),
    "design_calculations": ("Design calculations are enclosed", "calculation of the area"),
    "traffic_management_plan": ("Traffic management plan during construction", "traffic management at junctions is poor"),
    "eia": ("Environmental impact assessment for the project", "environmental clearance is not required"),
    "emp": ("Environmental management plan with costs", "management of the project"),
    "rap": ("Resettlement action plan for the affected families", "action plan for the works"),
    "landholdings": ("Schedule of landholdings from revenue records", "land holdings were not surveyed"),
    "cadastral": ("LA plans on cadastral maps", "village maps"),
    "compensatory_afforestation": ("Compensatory afforestation land identified at Sagbara", "Cost of Forest Clearance and Compensatory Afforestation (Lump Provision)"),
    "trees_felled": ("Tree felling along the alignment", "trees along the road"),
    "utility_relocation_plan": ("Utility relocation plan agreed with the DISCOM", "relocation of the toll plaza"),
    "eirr_firr": ("The EIRR is 14.2 %", "the internal road"),
    "la_plans": ("Land acquisition plans are enclosed", "land acquisition cost"),
    "morth_specifications": ("MoRTH Specifications for Road and Bridge Works are followed", "MoRTH circular"),
}


def rows(facts, rtype):
    result = {}
    for f in facts:
        if f.record_type == rtype:
            result.setdefault(f.record_key, {})[f.field] = f
    return result


def verified(facts, fi):
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    try:
        result = verify_all(facts, ctx)
        bad = [(f.record_key, f.field, f.reason) for f in result if f.verification != V.verified]
        assert not bad, bad[:8]
        return result
    finally:
        ctx.close()


@pytest.fixture(scope="module")
def mr(sample):
    return inspect(find(sample, "*Main Report*.pdf"))


@pytest.fixture(scope="module")
def report(mr):
    from dpr_ingest.parsers.completeness import parse_report_items
    return parse_report_items(mr)


@pytest.fixture(scope="module")
def pp(sample):
    from dpr_ingest.parsers.completeness import parse_drawing_sheets
    fi = inspect(find(sample, "*Plan & Profile.pdf"))
    return fi, parse_drawing_sheets(fi)


@pytest.mark.parametrize("kind", EXAMPLES)
def test_vocabulary_positive_and_negative(kind):
    from dpr_ingest.parsers.completeness import item_matches, vocabulary
    assert {k for k, e in vocabulary().items() if not e.get("structured")} == set(EXAMPLES)
    positive, negative = EXAMPLES[kind]
    assert item_matches(kind, positive), (kind, positive)
    assert not item_matches(kind, negative), (kind, negative)


def test_main_report_items_and_pages(report, mr):
    found = {r["kind"].value_norm: r for r in rows(report, "report_item").values()}
    expected = {
        "name_of_work": 1, "scope": 1, "authority": 9, "start_end_chainage": 9,
        "districts": 9, "villages": 46, "location_map": 13,
        "existing_lanes": 11, "existing_pavement_type": 11, "existing_row": 11,
        "existing_bridges": 11, "level_crossings": 12,
        "seismic_zone": 39, "rainfall": 39, "temperature": 39,
        # batch 11 presence items, read by eye: inventory and condition survey, EIA chapter, borrow areas, EIRR
        "road_inventory": 20, "condition_survey": 20, "eia": 38, "borrow_areas": 53, "eirr_firr": 56,
    }
    assert set(found) == set(expected)
    for kind, page in expected.items():
        assert found[kind]["kind"].sources[0].page == page, kind
        assert found[kind]["found"].value_norm == "yes"
    assert "Rail Crossings" in found["level_crossings"]["found"].value_raw
    verified(report, mr)


def test_existing_row_lengths(mr):
    from dpr_ingest.parsers.completeness import parse_existing_row_lengths
    facts = parse_existing_row_lengths(mr)
    r, = rows(facts, "existing_row_length").values()
    assert r["bands_km"].value_norm == pytest.approx(56.35)
    assert r["existing_km"].value_norm == pytest.approx(56.355)
    assert r["difference_km"].value_norm == pytest.approx(0.005)
    assert r["difference_km"].inputs
    assert r["bands_km"].sources[0].page == 11
    verified(facts, mr)


def test_pp_paper_scales_and_stated_range(pp):
    fi, facts = pp
    r = rows(facts, "drawing_sheet")
    assert len(r) == 83
    assert {x["paper"].value_norm for x in r.values()} == {"A3"}
    sheet = next(x for x in r.values() if x["page"].value_norm == 2)
    assert sheet["scale_h"].value_norm == 3000
    assert sheet["scale_v"].value_norm == 300
    assert sheet["plan_scale"].value_norm == 2700
    assert sheet["from_km"].value_norm == pytest.approx(116.670)
    assert sheet["to_km"].value_norm == pytest.approx(117.000)
    assert sheet["span_km"].value_norm == pytest.approx(0.330)
    cover = next(x for x in r.values() if x["page"].value_norm == 1)
    assert "scale_h" not in cover and "scale_v" not in cover
    verified(facts, fi)


def test_paper_metadata_is_rechecked(pp):
    fi, facts = pp
    f = next(f for f in facts if f.field == "width_pt")
    bad = f.model_copy(update={"value_raw": "1684.0", "value_norm": 1684.0})
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    try:
        assert verify_all([bad], ctx)[0].verification == V.failed
    finally:
        ctx.close()


def test_drawing_kinds_are_titles_not_plan_symbols(sample):
    from dpr_ingest.parsers.completeness import parse_report_items
    expected = {"plan_profile": "*Plan & Profile.pdf", "tcs": "*TCS -02*.pdf",
                "signs_markings": "*Furniture*.pdf"}
    for kind, pattern in expected.items():
        fi = inspect(find(sample, pattern))
        facts = parse_report_items(fi)
        kinds = {r["kind"].value_norm for r in rows(facts, "report_item").values()}
        # pp_* / tcs_*: what a drawing shows (D8, V5), not drawing titles
        assert {k for k in kinds if not k.startswith(("pp_", "tcs_"))} == {kind}
        verified(facts, fi)


@pytest.mark.parametrize("name,title,expected", [
    ("Drainage Design Report.pdf", "", "drainage_report"),
    ("Engineering Report.pdf", "", "engineering_report"),
    ("Geotechnical Investigation Report.pdf", "", "geotech_report"),
    ("Field Data Appendix.pdf", "", "field_data_volume"),
    ("Volume.pdf", "DRAINAGE DESIGN REPORT", "drainage_report"),
    ("Volume.pdf", "SUB-SOIL EXPLORATION REPORT", "geotech_report"),
    ("Volume.pdf", "FIELD AND DESIGN INPUT DATA APPENDIX", "field_data_volume"),
])
def test_new_report_classification(name, title, expected):
    assert classify(name, title).value == expected


def test_classification_uses_second_page_title(tmp_path):
    path = tmp_path / "Volume.pdf"
    with pymupdf.open() as d:
        d.new_page().insert_text((40, 60), "VOLUME II")
        d.new_page().insert_text((40, 60), "ENGINEERING REPORT")
        d.save(path)
    assert inspect(path).doc_type.value == "engineering_report"


def test_report_requirement_is_not_a_submitted_report_title():
    assert classify("Volume.pdf", "The Engineering Report shall be supplied.") == DocType.unknown
    assert classify("Geotechnical Report.pdf", "").value == "geotech_report"


def test_requirement_sentence_is_not_a_location_map(tmp_path):
    from dpr_ingest.parsers.completeness import parse_report_items
    path = tmp_path / "Main Report.pdf"
    with pymupdf.open() as d:
        d.new_page().insert_text((40, 60), "A Location Map shall be submitted with the final report.")
        d.save(path)
    assert parse_report_items(inspect(path)) == []


def test_drawing_filename_can_establish_a_kind(tmp_path):
    from dpr_ingest.parsers.completeness import parse_report_items
    path = tmp_path / "Junction Layout.pdf"
    with pymupdf.open() as d:
        d.new_page()
        d.save(path)
    fi = inspect(path)
    facts = parse_report_items(fi)
    assert {r["kind"].value_norm for r in rows(facts, "report_item").values()} == {"junction_layout"}
    verified(facts, fi)


def test_required_reports_absent_from_real_package(sample):
    from dpr_ingest.inventory import scan
    have = {f.doc_type.value for f in scan(sample)}
    assert not have & {"drainage_report", "engineering_report", "geotech_report", "field_data_volume"}


def readable_document(st, doc="main_report", file_id="a", scanned=None):
    import json
    st.add_file(file_id, "unused.pdf", "report.pdf", doc, file_id, 1, 1,
                json.dumps({"scanned_pages": scanned or []}))
    st.add_chunk(Chunk(file_id=file_id, page=1, text="A readable substantive report page."))


def test_required_item_missing_counts_and_honest_outcomes(tmp_path):
    from dpr_ingest.rules.checks import check_required_item
    from dpr_ingest.rules.outcome import outcome
    from rulehelp import SETTINGS, add, rule, store
    st = store(tmp_path)
    readable_document(st)
    add(st, "main_report", "one", "report_item", kind="scope", name="Scope of work", found="yes")
    st.build_flat_tables()
    r = rule(check_type="required_item", category="Completeness", doc="main_report",
             kinds=["scope", "authority", "plan_provision"])
    hits = check_required_item(r, st, SETTINGS)
    assert {h.values["kind"] for h in hits} == {"authority", "plan_provision"}
    o = outcome(r, st, SETTINGS, len(hits))
    assert (o["confidence"], o["checked"], o["findings"]) == ("green", 3, 2)
    assert "missing" in o["reason"] and "Scope of work" in o["reason"]
    missing = r.model_copy(update={"params": {"doc": "engineering_report", "kinds": ["scope"]}})
    assert check_required_item(missing, st, SETTINGS) == []
    assert outcome(missing, st, SETTINGS, 0)["confidence"] == "red"


def test_required_item_unreadable_and_partial_are_not_green(tmp_path):
    from dpr_ingest.rules.checks import check_required_item
    from dpr_ingest.rules.outcome import outcome
    from rulehelp import SETTINGS, rule, store
    st = store(tmp_path)
    st.add_file("a", "unused.pdf", "scan.pdf", "main_report", "a", 1, 0, '{"scanned_pages":[1]}')
    st.build_flat_tables()
    r = rule(check_type="required_item", doc="main_report", kinds=["scope"])
    assert check_required_item(r, st, SETTINGS) == []
    assert outcome(r, st, SETTINGS, 0)["confidence"] == "red"
    st.add_chunk(Chunk(file_id="a", page=1, text="A page was read."))
    assert outcome(r, st, SETTINGS, 1)["confidence"] == "orange"


def test_required_item_minimum_counts_distinct_documents(tmp_path):
    from dpr_ingest.rules.checks import check_required_item
    from rulehelp import SETTINGS, add, rule, store
    st = store(tmp_path)
    readable_document(st)
    add(st, "main_report", "one", "report_item", kind="scope", found="yes")
    st.build_flat_tables()
    r = rule(check_type="required_item", doc="main_report", kinds=["scope"], min_count=2)
    assert len(check_required_item(r, st, SETTINGS)) == 1


def test_required_item_validation():
    from dpr_ingest.rules.model import flat_columns
    from rulehelp import rule
    for params in ({"doc": "nope", "kinds": ["scope"]},
                   {"doc": "main_report", "kinds": ["nope"]},
                   {"doc": "main_report", "kinds": []},
                   {"doc": "main_report", "kinds": ["scope"], "min_count": 0}):
        assert rule(check_type="required_item", **params).validate_params(flat_columns())


def test_project_limits_link_and_match(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import check_match
    from rulehelp import SETTINGS, add, rule, store
    st = store(tmp_path)
    add(st, "main_report", "a", "project_limits", start_km=116.670, end_km=172.900)
    add(st, "schedule_b", "b", "project_limits", start_km=116.700, end_km=172.900)
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type="match", link_type="project_limits", doc_a="*", doc_b="*",
             fields=["start_km", "end_km"], tolerance=0.0005)
    hit, = check_match(r, st, SETTINGS)
    assert (hit.values["a"], hit.values["b"]) == (116.670, 116.700)
    assert len(hit.fact_ids) == 2


def test_contents_entry_does_not_establish_an_item(tmp_path):
    from dpr_ingest.parsers.completeness import parse_report_items
    path = tmp_path / "Main Report.pdf"
    with pymupdf.open() as d:
        d.new_page().insert_text((40, 60), "TABLE OF CONTENTS\nGeology ........ 40\nLocation Map ........ 12")
        d.save(path)
    assert parse_report_items(inspect(path)) == []


def test_scale_check_skips_unreadable_cover_and_sheet_length_rule_is_on(pp, tmp_path):
    from dpr_ingest.rules.checks import check_threshold
    from dpr_ingest.rules.model import load_catalogue
    from dpr_ingest.rules.outcome import outcome
    from rulehelp import SETTINGS, store
    fi, facts = pp
    st = store(tmp_path)
    st.add_file(fi.file_id, fi.path, fi.name, fi.doc_type.value, fi.sha256, fi.pages, len(fi.text_pages))
    st.add_facts(verified(facts, fi))
    st.build_flat_tables()
    cat = {r.rule_id: r for r in load_catalogue()}
    o = outcome(cat["PP-SCALE"], st, SETTINGS, len(check_threshold(cat["PP-SCALE"], st, SETTINGS)))
    assert o["confidence"] == "orange" and o["checked"] > 0 and o["skipped"] >= 1
    assert cat["PP-KM-PER-SHEET"].enabled and cat["PP-KM-PER-SHEET"].params["limit"] == 1.0
    assert "one km in one sheet" in cat["PP-KM-PER-SHEET"].clause


def test_plan_and_profile_horizontal_scales_are_both_checked():
    from dpr_ingest.rules.model import load_catalogue
    rules = {r.rule_id: r for r in load_catalogue()}
    assert rules['PP-PLAN-SCALE'].params['field'] == 'plan_scale'
    assert rules['PP-PLAN-SCALE'].params['limit'] == 2500
    assert rules['PP-SCALE'].params['field'] == 'scale_h'


@pytest.mark.parametrize("kind,text", [
    ("wind", "Wind speed is not available."),
    ("junction_layout", "Junction layout not provided"),
    ("location_map", "Location map not included"),
])
def test_explicit_absence_is_not_presence(kind, text):
    from dpr_ingest.parsers.completeness import item_matches
    assert not item_matches(kind, text)


def test_standard_title_and_unpunctuated_table_label():
    from dpr_ingest.parsers.completeness import item_matches
    assert item_matches("name_of_work", "Name of work Widening of the project highway")
    assert classify("Volume.pdf", "PLAN AND PROFILE") == DocType.plan_profile


def test_existing_check_evidence_values_stay_unchanged(tmp_path):
    from dpr_ingest.rules.checks import check_match, check_required_document
    from dpr_ingest.link import link_all
    from rulehelp import SETTINGS, add, rule, store
    st = store(tmp_path)
    missing = rule(check_type="required_document", doc_types=["schedule_a"])
    assert check_required_document(missing, st, SETTINGS)[0].values == {"doc_type": "schedule_a"}
    add(st, "main_report", "a", "project_length", kind="design", length_km=20.0)
    add(st, "presentation", "b", "project_length", kind="design", length_km=22.0)
    st.build_flat_tables()
    link_all(st)
    compare = rule(check_type="match", link_type="length", doc_a="main_report", doc_b="presentation",
                   fields=["length_km"], tolerance=0)
    assert "field_name" not in check_match(compare, st, SETTINGS)[0].values


def test_range_comparison_with_missing_endpoint_is_not_green(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.outcome import outcome
    from rulehelp import SETTINGS, add, rule, store
    st = store(tmp_path)
    add(st, "main_report", "a", "project_limits", start_km=20.5, end_km=61.25)
    add(st, "schedule_b", "b", "project_limits", start_km=20.5)
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type="match", link_type="project_limits", doc_a="*", doc_b="*",
             fields=["start_km", "end_km"], tolerance=0.0005)
    assert outcome(r, st, SETTINGS, 0)["confidence"] != "green"


@pytest.mark.parametrize('phrase', ['No location map is provided.', 'A location map is not yet available.'])
def test_absent_map_statement_does_not_prove_presence(tmp_path, phrase):
    from dpr_ingest.parsers.completeness import parse_report_items
    path = tmp_path / 'Main Report.pdf'
    with pymupdf.open() as d:
        d.new_page().insert_text((40, 60), phrase)
        d.save(path)
    assert parse_report_items(inspect(path)) == []


def test_embedded_drawing_title_in_other_report(tmp_path):
    from dpr_ingest.parsers.completeness import parse_report_items
    path = tmp_path / 'Engineering Report.pdf'
    with pymupdf.open() as d:
        d.new_page().insert_text((40, 60), 'TITLE: JUNCTION LAYOUT')
        d.save(path)
    fi = inspect(path)
    assert fi.doc_type == DocType.engineering_report
    facts = parse_report_items(fi)
    assert {r['kind'].value_norm for r in rows(facts, 'report_item').values()} == {'junction_layout'}
    verified(facts, fi)


def test_one_sided_wildcard_does_not_silently_skip_a_range_mismatch(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import check_match
    from rulehelp import SETTINGS, add, rule, store
    st = store(tmp_path)
    add(st, 'main_report', 'a', 'project_limits', start_km=20.5, end_km=61.25)
    add(st, 'schedule_b', 'b', 'project_limits', start_km=20.6, end_km=61.25)
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type='match', link_type='project_limits', doc_a='*', doc_b='main_report',
             fields=['start_km', 'end_km'], tolerance=0.0005)
    hit, = check_match(r, st, SETTINGS)
    assert (hit.values['a'], hit.values['b']) == (20.6, 20.5)
