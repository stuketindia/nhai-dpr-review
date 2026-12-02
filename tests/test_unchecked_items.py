"""Batch 11: AI support for every checklist item the tool did not check, plus presence checks where a clear marker exists.
Spec: docs/superpowers/specs/2026-12-02-full-coverage-design.md"""
import re
from pathlib import Path

import pytest

from dpr_ingest.inventory import inspect

CHECKLIST = Path(__file__).resolve().parents[1] / "docs" / "dpr-review-checklist.md"
BATCH11 = ["A8", "A9", "A12", "A13", "A18", "B7", "B8", "B9", "B10", "C17", "D1", "D2", "D3", "D6", "D7", "E14", "F9",
           "G1", "G2", "G3", "G4", "G5", "G6", "G20", "H1", "H2", "H3", "H4", "H8", "H9", "H10", "H11", "H13", "J1",
           "J2", "J8", "J9", "J11", "K1", "K3", "K4", "K5", "K15", "L8", "N1", "N2", "N3", "N4", "N5", "N6", "N7",
           "N8", "P1", "P3", "P5", "P6", "P7", "Q1", "Q2", "Q3", "R4", "S4", "T2", "T3", "V6", "W1"]


def _rows():
    out = {}
    for line in CHECKLIST.read_text().splitlines():
        if re.match(r"\| [A-Z]\d+ \|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            out[cells[0]] = cells[3]
    return out


def test_every_item_has_tool_support():
    """No checklist row is left as 'No' or 'Partly': each is code, AI, manual or switched off."""
    left = {k: v for k, v in _rows().items() if v.startswith(("No", "Partly"))}
    assert left == {}


def test_batch11_ai_rules():
    from dpr_ingest.models import DocType
    from dpr_ingest.rules.model import load_catalogue
    rules = {r.rule_id: r for r in load_catalogue()}
    docs = {d.value for d in DocType}
    for item in BATCH11:
        r = rules[f"AI-{item}"]
        assert r.enabled and r.check_type.value == "ai", item
        assert f"checklist {item})" in r.clause, item
        assert r.params["question"].endswith("?") and r.params["keywords"], item
        assert set(r.params["docs"]) <= docs, item


def test_presence_rules_point_at_known_items():
    from dpr_ingest.parsers.completeness import vocabulary
    from dpr_ingest.rules.model import load_catalogue
    has = [r for r in load_catalogue() if r.rule_id.startswith("HAS-")]
    assert len(has) == 37
    for r in has:
        assert r.check_type.value == "required_item" and set(r.params["kinds"]) <= set(vocabulary()), r.rule_id


@pytest.fixture(scope="module")
def found(sample):
    from dpr_ingest.parsers.completeness import parse_report_items
    kinds = set()
    for p in sorted(sample.rglob("*.pdf")):
        kinds |= {f.value_norm for f in parse_report_items(inspect(p)) if f.field == "kind"}
    return kinds


def test_presence_on_nh753b(found):
    """Read by eye: the Main Report's inventory and condition survey (p. 20), borrow areas (p. 53), EIA chapter (p. 38),
    EIRR (p. 56); the pavement design calculations (p. 33); Schedule B's work zone traffic management plans (p. 58);
    Schedule A's utility relocation plan (p. 14); Schedule D's MoRTH Specifications (p. 2)."""
    batch11 = {"quality_assurance_plan", "inception_report", "compliance_report", "peer_review", "road_inventory",
               "cross_section_interval", "public_consultation", "test_pits", "condition_survey", "roughness_survey",
               "deflection_survey", "homogeneous_sections", "overlay_design", "borrow_areas", "mass_haul",
               "lab_tests", "water_tests", "boreholes", "irc78_investigation", "hydrology_study",
               "structure_condition", "design_calculations", "traffic_management_plan", "eia", "emp", "rap",
               "landholdings", "cadastral", "compensatory_afforestation", "trees_felled", "utility_relocation_plan",
               "eirr_firr", "la_plans", "morth_specifications"}
    assert found & batch11 == {"road_inventory", "condition_survey", "borrow_areas", "eia", "eirr_firr",
                               "design_calculations", "traffic_management_plan", "utility_relocation_plan",
                               "morth_specifications"}
