"""Two fixes before the demo:
1. AI checks: PyMuPDF numbers a deck's pages differently from its slides, so a slide quote must be checked against the
   slide's own text (as the assistant does), not a PDF page.
2. SUM-FEATURES-WORKBOOK: a workbook junction total read from a sheet whose rows lie outside the project is not this
   project's count, and must not be compared."""
import shutil

import pytest

EC = "Environmental Clearance (EC) is required only for highway projects exceeding 100 km in length"


@pytest.fixture
def pkg(package_db, tmp_path):
    from dpr_ingest.store import Store
    db = tmp_path / "pkg.db"
    shutil.copy(package_db, db)
    return Store(db)


def test_ai_check_keeps_a_quote_from_a_slide(pkg, tmp_path):
    from dpr_ingest.ai_review import run_ai_checks
    from dpr_ingest.rules.model import Rule
    rule = Rule(rule_id="AI-T2", enabled=True, check_type="ai", title="EC need stated", category="Environment",
                severity="Minor", clause="c", suggested_fix="f", message_template="{answer_words}",
                params={"question": "Is the need for environmental clearance assessed?", "satisfied_when": "stated",
                        "docs": ["presentation"], "keywords": ["environmental clearance", "100 km"]})

    class Fake:
        def ask_json(self, prompt):
            n = next(int(b.partition("]")[0]) for b in prompt.split("\n[")[1:]
                     if EC.lower() in " ".join(b.split()).lower())
            return {"answer": "yes", "reason": "Stated on the deck.", "evidence": [{"passage": n, "quote": EC}]}
    stats = run_ai_checks(pkg, Fake(), tmp_path / "c", rules=[rule])
    assert stats["errors"] == 0 and stats["quotes_rejected"] == 0
    facts = {f["field"]: f for f in pkg.facts() if f["record_key"] == "ai:AI-T2"}
    assert facts["answer"]["value_norm"] == "yes" and facts["quote_1"]["verification"] == "verified"
    assert pkg.query("SELECT page FROM sources WHERE fact_id=?", (facts["quote_1"]["id"],))[0]["page"] == 13


def test_ai_check_still_drops_a_made_up_slide_quote(pkg, tmp_path):
    from dpr_ingest.ai_review import run_ai_checks
    from dpr_ingest.rules.model import Rule
    rule = Rule(rule_id="AI-T3", enabled=True, check_type="ai", title="t", category="Environment", severity="Minor",
                clause="c", suggested_fix="f", message_template="{answer_words}",
                params={"question": "Is EC needed?", "satisfied_when": "stated", "docs": ["presentation"],
                        "keywords": ["environmental clearance"]})

    class Fake:
        def ask_json(self, prompt):
            return {"answer": "yes", "reason": "x",
                    "evidence": [{"passage": 1, "quote": "Environmental Clearance is required for every highway project"}]}
    run_ai_checks(pkg, Fake(), tmp_path / "c", rules=[rule])
    facts = {f["field"]: f for f in pkg.facts() if f["record_key"] == "ai:AI-T3"}
    assert facts["answer"]["value_norm"] == "unsupported" and "quote_1" not in facts


def test_junction_totals_from_a_sheet_outside_the_project_are_not_verified(package_db):
    from dpr_ingest.store import Store
    st = Store(package_db)
    rows = st.query("SELECT record_key, count, min_verification FROM feature_counts "
                    "WHERE doc_type='cost_estimate' AND kind LIKE '%junction'")
    assert rows and all(r["min_verification"] != "verified" for r in rows)   # NH-753B: 'Summ-Junction' is km 0 to 72


def test_workbook_junction_rule_skips_them(app_with_project):
    from dpr_ingest.rules.engine import findings, outcomes, run_rules
    app, pid = app_with_project
    run_id = run_rules(app, pid, "test")
    assert [f for f in findings(app, run_id=run_id) if f["rule_id"] == "SUM-FEATURES-WORKBOOK"] == []
    o = next(o for o in outcomes(app, run_id=run_id) if o["rule_id"] == "SUM-FEATURES-WORKBOOK")
    assert o["status"] != "passed" and "not verified" in o["reason"]


def _deck(tmp_path, hidden=False, off=False, tiny=False, hidden_slide=False):
    from pptx import Presentation
    from pptx.util import Emu, Pt
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    x = prs.slide_width + Emu(100000) if off else Emu(500000)
    tb = s.shapes.add_textbox(x, Emu(500000), Emu(6000000), Emu(800000))
    run = tb.text_frame.paragraphs[0].add_run()
    run.text = EC
    if tiny:
        run.font.size = Pt(1)
    if hidden:
        tb._element.nvSpPr.cNvPr.set("hidden", "1")
    if hidden_slide:
        s._element.set("show", "0")
    p = tmp_path / "deck.pptx"
    prs.save(p)
    return p


@pytest.mark.parametrize("kind", ["plain", "hidden", "off", "tiny", "hidden_slide"])
def test_slide_text_reads_only_what_a_reader_sees(tmp_path, kind):
    from dpr_ingest.ai_review import slide_text
    p = _deck(tmp_path, **({} if kind == "plain" else {kind: True}))
    text = slide_text(p, 1, {})
    assert (EC in text) == (kind == "plain")


def _deck_xml(tmp_path, how):
    """A slide whose text is hidden by inherited size, shrink-to-fit or no fill (set in the XML)."""
    from pptx import Presentation
    from pptx.oxml.ns import qn
    from pptx.util import Emu
    from lxml import etree
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    tb = s.shapes.add_textbox(Emu(500000), Emu(500000), Emu(6000000), Emu(800000))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = EC
    if how == "para_size":
        ppr = p._p.get_or_add_pPr()
        etree.SubElement(ppr, qn("a:defRPr")).set("sz", "100")
    elif how == "autofit":
        body = tb.text_frame._txBody.bodyPr
        etree.SubElement(body, qn("a:normAutofit")).set("fontScale", "5000")
        r.font._rPr.set("sz", "600")
    elif how == "nofill":
        etree.SubElement(r.font._rPr, qn("a:noFill"))
    elif how == "zero_size":
        r.font._rPr.set("sz", "0")
    elif how in ("alpha_pct", "alpha_low"):
        fill = etree.SubElement(r.font._rPr, qn("a:solidFill"))
        clr = etree.SubElement(fill, qn("a:srgbClr"))
        clr.set("val", "000000")
        etree.SubElement(clr, qn("a:alpha")).set("val", "0%" if how == "alpha_pct" else "500")
    elif how in ("patt_alpha", "alpha_nan", "alpha_mod"):
        tag = "a:pattFill" if how == "patt_alpha" else "a:solidFill"
        fill = etree.SubElement(r.font._rPr, qn(tag))
        clr = etree.SubElement(etree.SubElement(fill, qn("a:fgClr")) if how == "patt_alpha" else fill, qn("a:srgbClr"))
        clr.set("val", "000000")
        name, val = {"patt_alpha": ("a:alpha", "0"), "alpha_nan": ("a:alpha", "nan%"), "alpha_mod": ("a:alphaMod", "1000")}[how]
        etree.SubElement(clr, qn(name)).set("val", val)
    elif how == "autofit_pct":
        body = tb.text_frame._txBody.bodyPr
        etree.SubElement(body, qn("a:normAutofit")).set("fontScale", "5%")
        r.font._rPr.set("sz", "1800")
    path = tmp_path / "deck.pptx"
    prs.save(path)
    return path


@pytest.mark.parametrize("how", ["para_size", "autofit", "nofill", "zero_size", "alpha_pct", "alpha_low",
                                 "autofit_pct", "patt_alpha", "alpha_nan", "alpha_mod"])
def test_slide_text_leaves_out_inherited_tiny_and_unfilled_text(tmp_path, how):
    from dpr_ingest.ai_review import slide_text
    assert EC not in slide_text(_deck_xml(tmp_path, how), 1, {})


def test_parse_cache_is_keyed_by_the_code(tmp_path, monkeypatch):
    """A cache written by other parser code is never reused, whatever CACHE_VERSION says."""
    from dpr_ingest import pipeline
    fp = pipeline.code_fingerprint()
    assert fp and fp == pipeline.code_fingerprint()

    class FI:
        file_id, doc_type = "f1", type("D", (), {"value": "main_report"})()
    calls = []
    pipeline._cached(tmp_path, FI, "facts", lambda: calls.append(1) or [1])
    pipeline._cached(tmp_path, FI, "facts", lambda: calls.append(1) or [1])
    assert calls == [1]                                    # same code: cached
    monkeypatch.setattr(pipeline, "code_fingerprint", lambda: "other")
    pipeline._cached(tmp_path, FI, "facts", lambda: calls.append(2) or [2])
    assert calls == [1, 2]                                 # other code: parsed again
