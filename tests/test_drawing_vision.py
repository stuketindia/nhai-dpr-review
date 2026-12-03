"""Signs read from the road furniture drawings by shape and colour, and the sign schedule of the cost workbook.
Spec: docs/superpowers/specs/2026-12-03-drawing-vision-design.md"""
import pymupdf
import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import DocType, Fact, Method, Source, Verification as V
from dpr_ingest.verify import VerifyContext, verify

SHEET = 10  # 0-based index of the sheet counted by hand (km 125+000 to 126+000)


@pytest.fixture(scope="module")
def rf(sample):
    return inspect(find(sample, "*Road Furniture*.pdf"))


@pytest.fixture(scope="module")
def ce(sample):
    return inspect(find(sample, "Cost Estimate*.xlsx"))


@pytest.fixture(scope="module")
def sheet_symbols(rf):
    from dpr_ingest.parsers.symbols import detect_page
    with pymupdf.open(rf.path) as doc:
        return detect_page(doc[SHEET])


def recs(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def _centre(r):
    return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)


def _inside(pt, box, pad=0.0):
    return box[0] - pad <= pt[0] <= box[2] + pad and box[1] - pad <= pt[1] <= box[3] + pad


# ---- detection on the hand-checked sheet ----

def test_sheet_chevrons_counted_by_hand(sheet_symbols):
    """All 29 chevron boards the detector finds on this sheet are chevrons (checked by eye); three more touch a hazard
    bar or the sheet frame and come out unclassified rather than guessed."""
    kinds = [s.kind for s in sheet_symbols]
    assert kinds.count("chevron") == 29
    assert kinds.count("unclassified") >= 2


def test_sheet_speed_rings_found_at_their_numbers(rf, sheet_symbols):
    """The speed limit signs on the sheet are red rings around the printed limit (40, 65, 65, and a 40 at the frame)."""
    with pymupdf.open(rf.path) as doc:
        words = [w for w in doc[SHEET].get_text("words") if w[4] in ("40", "65")]
    rings = [s.bbox for s in sheet_symbols if s.kind == "red_ring"]
    numbers_in_rings = sorted(w[4] for w in words if any(_inside(_centre(w[:4]), b) for b in rings))
    assert numbers_in_rings == ["40", "40", "65", "65"]


def test_sheet_triangles_and_hazard_markers(sheet_symbols):
    """Checked by eye: the three triangles and three hazard markers found are real; a fourth triangle touching red
    chainage text is unclassified, and one cut by the sheet frame is not found."""
    kinds = [s.kind for s in sheet_symbols]
    assert kinds.count("red_triangle") == 3
    assert kinds.count("hazard_marker") == 3


def test_symbol_boxes_are_in_page_points(rf, sheet_symbols):
    with pymupdf.open(rf.path) as doc:
        r = doc[SHEET].mediabox
    for s in sheet_symbols:
        x0, y0, x1, y1 = s.bbox
        assert 0 <= x0 < x1 <= r.width and 0 <= y0 < y1 <= r.height
        assert max(x1 - x0, y1 - y0) < 60  # a sign, not a table


# ---- facts and verification at source ----

@pytest.fixture(scope="module")
def sheet_facts(rf):
    from dpr_ingest.parsers.symbols import parse_drawn_signs
    return parse_drawn_signs(rf, pages=[SHEET])


def test_each_drawn_sign_is_found_again_at_source(rf, sheet_facts):
    from dpr_ingest.pipeline import verify_all
    out = verify_all(sheet_facts, VerifyContext(paths={rf.file_id: rf.path}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification != V.verified]
    assert not bad, bad[:5]
    signs = [f for f in out if f.record_type == "drawn_sign"]
    assert signs and all(f.method == Method.symbol and f.sources[0].page == SHEET + 1 for f in signs)


def test_sign_counts_per_kind(sheet_facts):
    """Of the 29 chevrons drawn on the sheet (125+000 to 126+000), two lie past 126+000 and one just before 125+000:
    those are counted on the neighbouring sheets, which draw them too."""
    counts = {r["kind"].value_norm: r for r in recs(sheet_facts, "sign_count").values()}
    assert counts["chevron"]["count"].value_norm == 26
    assert counts["chevron"]["name"].value_norm == "Chevron signs"
    assert counts["chevron"]["unclassified"].value_norm >= 2
    assert all(r["count"].method == Method.derived and r["count"].inputs for r in counts.values())


def test_chainage_estimate_projects_beyond_the_last_label():
    from dpr_ingest.parsers.symbols import estimate_km
    anchors = [(125.9, (0.0, 0.0)), (126.0, (100.0, 0.0))]
    assert estimate_km((50.0, 8.0), anchors) == pytest.approx(125.95)
    assert estimate_km((120.0, -5.0), anchors) == pytest.approx(126.02)
    assert estimate_km((5.0, 5.0), []) is None


def test_overlapping_sheets_count_a_sign_once(rf):
    from dpr_ingest.parsers.symbols import parse_drawn_signs
    both = parse_drawn_signs(rf, pages=[SHEET, SHEET + 1])
    one = parse_drawn_signs(rf, pages=[SHEET + 1])
    def chev(facts):
        return next(r["count"].value_norm for r in recs(facts, "sign_count").values() if r["kind"].value_norm == "chevron")
    assert chev(both) == 26 + chev(one)


def test_a_sign_cited_on_an_empty_area_fails(rf):
    """The title block corner has no sign: a fact claiming a chevron there must not survive verification."""
    with pymupdf.open(rf.path) as doc:
        r = doc[SHEET].mediabox
    f = Fact(record_type="drawn_sign", record_key="x", field="kind", value_raw="chevron", value_norm="chevron",
             sources=[Source(file_id=rf.file_id, file_name=rf.path.name, doc_type=DocType.road_furniture,
                             page=SHEET + 1, bbox=(2, 2, 20, 20))],
             method=Method.symbol, extractor_ver="t")
    assert r.width > 20
    assert verify(f, VerifyContext(paths={rf.file_id: rf.path})).verification == V.failed


def test_a_sign_cited_as_the_wrong_kind_fails(rf, sheet_facts):
    chev = next(f for f in sheet_facts if f.record_type == "drawn_sign" and f.value_norm == "chevron")
    wrong = chev.model_copy(update={"value_raw": "red_ring", "value_norm": "red_ring"})
    assert verify(wrong, VerifyContext(paths={rf.file_id: rf.path})).verification == V.failed


# ---- the workbook's sign schedule ----

def test_sign_schedule_totals(ce):
    from dpr_ingest.parsers.symbols import parse_sign_schedule
    facts = parse_sign_schedule(ce)
    totals = {r["kind"].value_norm: r["count"].value_norm for r in recs(facts, "sign_count").values()}
    assert totals == {"chevron": 550, "hazard_marker": 492, "red_triangle": 635, "red_ring": 509}
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={ce.file_id: ce.path}))
    bad = [(f.record_key, f.field, f.reason) for f in out if f.verification != V.verified]
    assert not bad, bad[:5]


def test_pipeline_runs_both_parsers():
    import inspect as ins
    import dpr_ingest.pipeline as pipeline
    src = ins.getsource(pipeline)
    assert "parse_drawn_signs(fi)" in src and "parse_sign_schedule(fi)" in src


# ---- the rule ----

def test_drawn_and_priced_counts_compared(tmp_path):
    from rulehelp import SETTINGS, add, rule, store
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import check_match
    st = store(tmp_path)
    add(st, "road_furniture", "rf:SIGN#chevron", "sign_count", kind="chevron", name="Chevron signs", count=853,
        unclassified=160)
    add(st, "cost_estimate", "ce:SIGNS#chevron", "sign_count", kind="chevron", name="Chevron signs", count=550)
    add(st, "road_furniture", "rf:SIGN#red_ring", "sign_count", kind="red_ring", name="Red-ringed signs", count=20,
        unclassified=160)
    add(st, "cost_estimate", "ce:SIGNS#red_ring", "sign_count", kind="red_ring", name="Red-ringed signs", count=20)
    st.build_flat_tables()
    link_all(st)
    r = rule(check_type="match", category="BOQ", link_type="sign_count", doc_a="road_furniture",
             doc_b="cost_estimate", fields=["count"], tolerance=0)
    assert [(h.values["a"], h.values["b"]) for h in check_match(r, st, SETTINGS)] == [(853, 550)]


def test_rule_in_catalogue_is_capped_orange():
    from dpr_ingest.rules.model import load_catalogue
    r = next(r for r in load_catalogue() if r.rule_id == "SIGN-DRAWN-PRICED")
    assert r.enabled and r.check_type == "match"
    assert r.params["link_type"] == "sign_count" and r.params["confidence_cap"] == "orange"
    assert "Works Manual" in r.clause
