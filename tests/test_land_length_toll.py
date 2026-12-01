import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.project_facts import (clearance_answer, parse_clearances, parse_land, parse_lengths,
                                              parse_toll_gaps)
from dpr_ingest.verify import VerifyContext


def recs(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def values(facts, rtype, field):
    out = {}
    for r in recs(facts, rtype).values():
        out.setdefault(r["kind"].value_norm, []).append(r[field].value_norm)
    return {k: sorted(v) for k, v in out.items()}


def verified(facts, fi):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification != V.verified]
    assert not bad, bad[:5]


@pytest.fixture(scope="module")
def mr(sample):
    return inspect(find(sample, "*Main Report*.pdf"))


@pytest.fixture(scope="module")
def deck(sample):
    return inspect(find(sample, "PATSC PPT*.pptx"))


# ---- unit ----

def test_clearance_answer():
    assert clearance_answer("Yes") == "yes"
    assert clearance_answer("Forest diversion proposal under process") == "yes"
    assert clearance_answer("Clearance will be required for Eco-Sensitive Zone") == "yes"
    assert clearance_answer("Will not be needed as realignment is proposed") == "no"
    assert clearance_answer("Wildlife clearance is not required for the subject section") == "no"
    assert clearance_answer("NA") is None and clearance_answer("-") is None


# ---- land ----

def test_main_report_land(mr):
    facts = parse_land(mr)
    v = values(facts, "land_area", "area_ha")
    assert v["total"] == [259.9149]                       # p. 46 table Total row (the text repeats it: read once)
    assert v["existing"] == [122.6518]
    assert v["additional"] == [137.2631, 163.4213]        # p. 46 text vs p. 27 Table 6-2: the report disagrees
    assert v["private"] == [68.222, 70.0778]
    assert v["government"] == [129.806] and v["forest"] == [60.0315]
    verified(facts, mr)


def test_deck_land(deck):
    facts = parse_land(deck)
    v = values(facts, "land_area", "area_ha")
    assert v == {"total": [291.9575], "existing": [122.6518], "forest": [62.9541], "private": [70.0826],
                 "government": [36.269]}                  # the Total column, not the district columns
    verified(facts, deck)


# ---- length ----

def test_main_report_lengths(mr):
    facts = parse_lengths(mr)
    v = values(facts, "project_length", "length_km")
    assert set(v["design"]) == {56.228, 56.23}
    assert v["existing"] == [56.35, 56.355]                # equal after rounding
    verified(facts, mr)


def test_deck_lengths(deck):
    facts = parse_lengths(deck)
    v = values(facts, "project_length", "length_km")
    # 5.357 km: another project's title (Bijni-Mandi, NH-20) left on slide 1's background shape
    assert set(v["design"]) == {5.357, 56.23} and v["existing"] == [56.355]
    verified(facts, deck)


# ---- toll ----

def test_deck_toll_gaps(deck):
    facts = parse_toll_gaps(deck)
    rows = list(recs(facts, "toll_gap").values())
    computed = [r for r in rows if "toll_a_km" in r]
    assert len(computed) == 1 and computed[0]["gap_km"].value_norm == pytest.approx(50.24)
    assert computed[0]["primary"].value_norm == "yes"
    stated = sorted((r["gap_km"].value_norm, r["diff_km"].value_norm) for r in rows if "toll_a_km" not in r)
    assert [g for g, _ in stated] == [50.2, 50.24]
    assert stated[0][1] > 0.03 and stated[1][1] <= 0          # 50.20 disagrees with the chainages, 50.24 agrees
    assert all(r["primary"].value_norm == "no" for r in rows if "toll_a_km" not in r)
    verified(facts, deck)


def test_main_report_has_no_toll_gap(mr):
    assert parse_toll_gaps(mr) == []


# ---- clearances ----

def test_clearances(mr, deck):
    for fi in (mr, deck):
        facts = parse_clearances(fi)
        req = {r["kind"].value_norm: r["required"].value_norm for r in recs(facts, "clearance").values()}
        assert req == {"forest": "yes", "wildlife": "no", "environment": "no", "eco_sensitive": "yes"}, fi.name
        verified(facts, fi)
    ec = [r for r in recs(parse_clearances(deck), "clearance").values() if r["kind"].value_norm == "environment"]
    assert ec[0]["length_km"].value_norm == pytest.approx(56.23)


def test_deck_text_boxes_are_checked_against_the_slide(deck):
    from dpr_ingest.pipeline import verify_all
    f = next(f for f in parse_toll_gaps(deck) if f.field == "gap_km" and f.value_raw == "50.24"
             and f.sources[0].table_id and "_sh" in f.sources[0].table_id)
    bad = f.model_copy(update={"value_raw": "51.24", "value_norm": 51.24})
    assert verify_all([bad], VerifyContext(paths={deck.file_id: deck.path}))[0].verification == V.failed


# ---- links and checks ----

def test_linked_and_compared(tmp_path):
    from rulehelp import SETTINGS, add, rule, store
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import check_match, check_threshold
    st = store(tmp_path)
    add(st, "main_report", "main_report:LAND#total@p46_t1", "land_area", kind="total", area_ha=259.9149)
    add(st, "presentation", "presentation:LAND#total@s12_t1", "land_area", kind="total", area_ha=291.9575)
    add(st, "main_report", "main_report:LAND#existing@p46", "land_area", kind="existing", area_ha=122.6518)
    add(st, "presentation", "presentation:LAND#existing@s12_t1", "land_area", kind="existing", area_ha=122.6518)
    add(st, "main_report", "main_report:LEN#design@p26", "project_length", kind="design", length_km=56.228)
    add(st, "presentation", "presentation:LEN#design@s15", "project_length", kind="design", length_km=56.23)
    add(st, "main_report", "main_report:CLR#forest", "clearance", kind="forest", required="yes")
    add(st, "presentation", "presentation:CLR#forest", "clearance", kind="forest", required="no")
    add(st, "presentation", "presentation:TOLL#1", "toll_gap", gap_km=50.2, diff_km=0.035, primary="no")
    add(st, "presentation", "presentation:TOLL#chainages", "toll_gap", gap_km=50.24, primary="yes")
    st.build_flat_tables()
    link_all(st)
    land = rule(check_type="match", category="Cross-document", link_type="land", doc_a="main_report",
                doc_b="presentation", fields=["area_ha"], tolerance=0.001)
    assert [(h.values["a"], h.values["b"]) for h in check_match(land, st, SETTINGS)] == [(259.9149, 291.9575)]
    length = rule(check_type="match", category="Cross-document", link_type="length", doc_a="main_report",
                  doc_b="presentation", fields=["length_km"], tolerance=0.006)
    assert check_match(length, st, SETTINGS) == []
    clr = rule(check_type="match", category="Cross-document", link_type="clearance", doc_a="main_report",
               doc_b="presentation", fields=["required"])
    assert len(check_match(clr, st, SETTINGS)) == 1
    spacing = rule(table="toll_gaps", field="gap_km", op=">=", limit=60, unit="km",
                   conditions=[{"field": "primary", "op": "=", "value": "yes"}])
    assert [h.record_keys[0] for h in check_threshold(spacing, st, SETTINGS)] == ["presentation:TOLL#chainages"]
    stated = rule(table="toll_gaps", field="diff_km", op="<=", limit=0, unit="km", missing_ok=True)
    assert [h.record_keys[0] for h in check_threshold(stated, st, SETTINGS)] == ["presentation:TOLL#1"]
