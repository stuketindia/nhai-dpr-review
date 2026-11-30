import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.summary import cost_expectation, parse_cost_lines, parse_feature_counts, value_counts
from dpr_ingest.verify import VerifyContext


def recs(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def by_kind(facts):
    out = {}
    for r in recs(facts, "feature_count").values():
        out.setdefault(r["kind"].value_norm, []).append(r["count"].value_norm)
    return out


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


# ---- value cell reading (unit) ----

def test_value_counts_single_and_total():
    assert value_counts("05 Nos.", "major_bridge") == {"major_bridge": 5}
    assert value_counts("Total = 03 Nos. (New Construction)", "major_bridge") == {"major_bridge": 3}
    assert value_counts("01 No. (140+940 – Toll Plaza/MLFF)", "toll_plaza") == {"toll_plaza": 1}
    assert value_counts("26 Nos. (Incl. 01 Existing Bridge)", "minor_bridge") == {"minor_bridge": 26}
    assert value_counts("-", "vup") == {}


def test_value_counts_several_kinds_in_one_cell():
    assert value_counts("VUP – 07 Nos. (New Construction) LVUP – 12 Nos. PUP – 13 Nos.", "vup") == \
        {"vup": 7, "lvup": 12, "pup": 13}
    assert value_counts("Bus Shelters: 20 Nos. & Bus Bays: 07 Nos.", "bus_bay") == {"bus_shelter": 20, "bus_bay": 7}
    assert value_counts("07 Bays / 20 Shelter", "bus_bay") == {"bus_bay": 7, "bus_shelter": 20}
    assert value_counts("Box Culvert Total = 94 Nos. Reconstruction = 57 Nos.", "culvert") == {"box_culvert": 94}


def test_cost_expectation():
    lines = {"(A)": 840.4267873, "ii": 0.0840, "iii": 0.0830, "iv": 5.6030, "GST": 18.0}
    assert cost_expectation("IC & Pre-Operative expenses @ 1% on (A):", lines)[0] == pytest.approx(8.404267873)
    assert cost_expectation("Financing Cost @ 1.5% on Debt (70% of (A)):", lines)[0] == pytest.approx(8.8244812667)
    assert cost_expectation("O&M @ 2.5% of (A) with GST", lines)[0] == pytest.approx(24.7925902)
    assert cost_expectation("Total Estimated Project Cost (A+ii+iii+iv):", lines)[0] == \
        pytest.approx(840.4267873 + 0.0840 + 0.0830 + 5.6030)
    # not checkable from the label alone
    assert cost_expectation("Interest during Construction @ 10.13% p.a. on Debt:", lines) is None
    assert cost_expectation("Price Escalation @ 2.5% p.a. on (A):", lines) is None
    assert cost_expectation("GST @ 18% on Civil Cost", lines) is None
    assert cost_expectation("Labour Cess @ 1%", lines) is None


# ---- Main Report ----

def test_main_report_feature_counts(mr):
    facts = parse_feature_counts(mr)
    k = by_kind(facts)
    assert sorted(k["major_bridge"]) == [5, 5]          # Table 6-2 and the summary table
    assert sorted(k["pup"]) == [12, 12]
    assert sorted(k["box_culvert"]) == [92, 94]          # the Main Report disagrees with itself
    assert k["bus_bay"] == [7] and k["bus_shelter"] == [20]
    assert k["minor_junction"] == [49] and k["major_junction"] == [3]   # 'Proposed' column, not 'Current road'
    assert k["truck_layby"] == [2] and k["toll_plaza"] == [1, 1]
    verified(facts, mr)


def test_main_report_cost_abstract(mr):
    facts = parse_cost_lines(mr)
    rows = {r["ref"].value_norm: r for r in recs(facts, "cost_line").values() if "ref" in r}
    assert rows["(A)"]["amount_cr"].value_norm == pytest.approx(840.42678730)
    assert rows["ii"]["excess_cr"].value_norm <= 0              # 1 % of (A)
    assert rows["iii"]["excess_cr"].value_norm > 0.5             # computed on civil cost, label says (A)
    assert rows["(C)"]["excess_cr"].value_norm > 100             # label (A+ii+iii+iv), value uses (B)
    assert rows["(D)"]["excess_cr"].value_norm <= 0
    assert rows["(E)"]["excess_cr"].value_norm <= 0
    assert rows["viii"]["excess_cr"].value_norm <= 0             # with GST
    assert "excess_cr" not in rows["iv"] and "excess_cr" not in rows["vi"]   # p.a.: not checked
    assert rows["iv"]["formula"].value_norm == "yes" and rows["ii"]["formula"].value_norm == "yes"
    assert rows["ix"]["formula"].value_norm == "no"              # a lump sum states no computation
    total = next(r for r in recs(facts, "cost_line").values() if r["label"].value_norm.startswith("Total Project Cost"))
    assert total["excess_cr"].value_norm > 900                   # (B+C+D+E) counts B twice
    heads = {r["head"].value_norm: r["amount_cr"].value_norm for r in recs(facts, "cost_line").values() if "head" in r}
    assert heads["bus_bay"] == pytest.approx(0.7884312)
    assert heads["total_civil"] == pytest.approx(790.15238210)
    verified(facts, mr)


# ---- PATSC deck ----

def test_deck_feature_counts(deck):
    facts = parse_feature_counts(deck)
    k = by_kind(facts)
    assert k["major_bridge"] == [3] and k["minor_bridge"] == [26]
    assert k["vup"] == [7] and k["lvup"] == [12] and k["pup"] == [13]
    assert k["box_culvert"] == [94] and k["pipe_culvert"] == [22]
    assert k["bus_shelter"] == [20] and k["bus_bay"] == [7] and k["truck_layby"] == [2]
    assert k["minor_junction"] == [26] and k["junction_below_gss"] == [23]
    names = {r["kind"].value_norm: r["name"].value_norm for r in recs(facts, "feature_count").values()}
    assert names["pup"] == "pedestrian/cattle underpasses" and names["box_culvert"] == "box culverts"
    verified(facts, deck)


def test_deck_cost_abstract(deck):
    facts = parse_cost_lines(deck)
    rows = {r["ref"].value_norm: r for r in recs(facts, "cost_line").values() if "ref" in r}
    assert rows["(A)"]["amount_cr"].value_norm == pytest.approx(840.35)
    assert rows["(B)"]["excess_cr"].value_norm <= 0
    assert rows["iii"]["excess_cr"].value_norm > 0.4
    assert rows["(C)"]["excess_cr"].value_norm > 100
    heads = {r["head"].value_norm: r["amount_cr"].value_norm for r in recs(facts, "cost_line").values() if "head" in r}
    assert heads["bus_bay"] == pytest.approx(0.90)
    verified(facts, deck)


def test_deck_cells_are_checked_against_the_slide(deck):
    from dpr_ingest.pipeline import verify_all
    f = next(f for f in parse_feature_counts(deck) if f.field == "count" and f.value_norm == 13)
    bad = f.model_copy(update={"value_raw": "14 Nos.", "value_norm": 14})
    out = verify_all([bad], VerifyContext(paths={deck.file_id: deck.path}))
    assert out[0].verification == V.failed


def test_features_and_cost_lines_linked_and_compared(tmp_path):
    from rulehelp import SETTINGS, add, rule, store
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import check_match
    st = store(tmp_path)
    add(st, "main_report", "main_report:FEAT#pup@p26_t2", "feature_count", kind="pup", count=12)
    add(st, "main_report", "main_report:FEAT#pup@p58_t1", "feature_count", kind="pup", count=12)
    add(st, "main_report", "main_report:FEAT#box_culvert@p26_t2", "feature_count", kind="box_culvert", count=94)
    add(st, "main_report", "main_report:FEAT#box_culvert@p57_t1", "feature_count", kind="box_culvert", count=92)
    add(st, "presentation", "presentation:FEAT#pup@s16_t1", "feature_count", kind="pup", count=13)
    add(st, "main_report", "main_report:COST#bus_bay", "cost_line", head="bus_bay", amount_cr=0.7884312)
    add(st, "presentation", "presentation:COST#bus_bay", "cost_line", head="bus_bay", amount_cr=0.90)
    add(st, "main_report", "main_report:COST#(A)", "cost_line", ref="(A)", amount_cr=840.4267873)
    add(st, "presentation", "presentation:COST#(A)", "cost_line", ref="(A)", amount_cr=840.35)
    add(st, "main_report", "main_report:COST#ii", "cost_line", ref="ii", amount_cr=8.40426790)
    add(st, "presentation", "presentation:COST#ii", "cost_line", ref="ii", amount_cr=8.40)
    st.build_flat_tables()
    link_all(st)
    cross = rule(check_type="match", category="Cross-document", link_type="feature", doc_a="main_report",
                 doc_b="presentation", fields=["count"])
    hits = check_match(cross, st, SETTINGS)
    assert [(h.values["a"], h.values["b"]) for h in hits] == [(12, 13), (12, 13)]
    inner = rule(check_type="match", category="Cross-document", link_type="feature", doc_a="main_report",
                 doc_b="main_report", fields=["count"])
    assert sorted((h.values["a"], h.values["b"]) for h in check_match(inner, st, SETTINGS)) in ([(92, 94)], [(94, 92)])
    cost = rule(check_type="match", category="Cross-document", link_type="cost_line", doc_a="main_report",
                doc_b="presentation", fields=["amount_cr"], tolerance=0.006)
    assert {h.record_keys[0] for h in check_match(cost, st, SETTINGS)} == {"main_report:COST#bus_bay",
                                                                          "main_report:COST#(A)"}
