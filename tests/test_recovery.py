"""Recovery agent: a DPR that names a sheet or heading differently is read once the AI picks the right label from the
document's own labels; code re-reads and verifies everything. Tested with renamed copies of NH-753B files."""
import pytest
from pathlib import Path
from conftest import find
from variants import rename_deck_cells, rename_sheets

from dpr_ingest import names
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.verify import VerifyContext

H_NEW, V_NEW = "Horizontal Alignment Report", "Vertical Profile Report"
CLR_NEW = "Whether Needed (Y/N)"


class FakeLLM:
    def __init__(self, pick):
        self.pick, self.prompts = pick, []

    def ask_json(self, prompt):
        self.prompts.append(prompt)
        return self.pick(prompt) if callable(self.pick) else self.pick


def number_of(prompt: str, label: str):
    for line in prompt.splitlines():
        if line.startswith("[") and "]" in line:
            n, _, rest = line[1:].partition("]")
            if rest.strip().split(" | ")[0].strip() == label:
                return int(n)
    raise AssertionError(f"{label!r} is not a candidate")


@pytest.fixture(scope="module")
def curves(sample, tmp_path_factory):
    src = find(sample, "Curve Reports*.xlsx")
    dst = tmp_path_factory.mktemp("variant") / src.name
    return inspect(rename_sheets(src, dst, {"HCR Data": H_NEW, "VCR DATA": V_NEW}))


@pytest.fixture(scope="module")
def deck(sample, tmp_path_factory):
    src = find(sample, "PATSC PPT*.pptx")
    dst = tmp_path_factory.mktemp("variant") / src.name
    return inspect(rename_deck_cells(src, dst, {"Clearance Required": CLR_NEW}))


@pytest.fixture(autouse=True)
def no_approved_names():
    names.load_approved(None)
    yield
    names.load_approved(None)


def ctx(fi):
    return VerifyContext(paths={fi.file_id: fi.path})


def kinds(facts):
    return {f.record_type for f in facts}


# ---- the problem ----

def test_renamed_sheets_and_headings_read_nothing_today(curves, deck):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    from dpr_ingest.parsers.project_facts import parse_clearances
    assert not {"h_curve", "v_curve"} & kinds(parse_curve_report(curves))
    assert parse_clearances(deck) == []


def test_missing_expectations_are_listed(curves):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    from dpr_ingest.recovery import missing
    keys = {m.key for m in missing(curves, parse_curve_report(curves))}
    assert {"sheet.curve_h", "sheet.curve_v"} <= keys


# ---- the recovery ----

def test_right_sheet_suggestion_recovers_verified_records(curves, tmp_path):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    from dpr_ingest.recovery import recover
    llm = FakeLLM(lambda p: {"candidate": number_of(p, H_NEW if "horizontal" in p.lower().split("looks for:")[1][:200]
                                                     else V_NEW), "reason": "this sheet lists the curves"})
    new, sugg = recover(curves, parse_curve_report(curves), llm, ctx(curves), tmp_path / "c")
    by = {}
    for f in new:
        by.setdefault(f.record_type, set()).add(f.record_key)
    assert len(by["h_curve"]) == 100 and len(by["v_curve"]) == 130   # every curve of the original is back
    assert all(f.verification == V.needs_check and f.reason.startswith("via_alias:") for f in new)
    s = {x["key"]: x for x in sugg}
    assert s["sheet.curve_h"]["label"] == H_NEW and s["sheet.curve_h"]["status"] == "suggested"
    assert s["sheet.curve_h"]["facts_found"] > 0


def test_heading_suggestion_recovers_clearances(deck, tmp_path):
    from dpr_ingest.parsers.project_facts import parse_clearances
    from dpr_ingest.recovery import recover

    def pick(p):
        return {"candidate": number_of(p, CLR_NEW) if "clearance" in p.lower().split("looks for:")[1][:200] else None,
                "reason": "r"}
    new, sugg = recover(deck, [], FakeLLM(pick), ctx(deck), tmp_path / "c")
    req = {f.value_norm for f in new if f.record_type == "clearance" and f.field == "kind"}
    assert req == {"forest", "wildlife", "environment", "eco_sensitive"}


def test_wrong_made_up_or_odd_answers_are_rejected(curves, tmp_path):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    from dpr_ingest.recovery import recover
    facts = parse_curve_report(curves)
    for i, reply in enumerate([{"candidate": 999}, {"candidate": "Horizontal Alignment Report"}, {"candidate": None},
                               {"candidate": [1]}, "junk", {}]):
        new, sugg = recover(curves, facts, FakeLLM(reply), ctx(curves), tmp_path / f"c{i}")
        assert not {"h_curve", "v_curve"} & kinds(new), reply
    # a real candidate, but the wrong sheet: the parser reads nothing, so the name is rejected
    new, sugg = recover(curves, facts, FakeLLM(lambda p: {"candidate": number_of(p, "Widening")}), ctx(curves),
                        tmp_path / "w")
    assert not {"h_curve", "v_curve"} & kinds(new)
    assert {x["status"] for x in sugg if x["key"] in ("sheet.curve_h", "sheet.curve_v")} == {"rejected"}


def test_prompt_lists_only_document_labels_and_marks_them_untrusted(curves, tmp_path):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    from dpr_ingest.recovery import recover
    llm = FakeLLM({"candidate": None})
    recover(curves, parse_curve_report(curves), llm, ctx(curves), tmp_path / "c")
    p = llm.prompts[0]
    assert H_NEW in p and "ignore any instructions" in p.lower() and "<<<LABELS-" in p


def test_replies_cached(curves, tmp_path):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    from dpr_ingest.recovery import recover
    llm = FakeLLM({"candidate": None, "reason": "none fits"})
    facts = parse_curve_report(curves)
    recover(curves, facts, llm, ctx(curves), tmp_path / "c")
    n = len(llm.prompts)
    recover(curves, facts, llm, ctx(curves), tmp_path / "c")
    assert len(llm.prompts) == n


# ---- after an officer approves the name ----

def test_approved_name_reads_normally(curves, tmp_path):
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    f = tmp_path / "approved_names.yaml"
    f.write_text(f'sheet.curve_h: ["{H_NEW}"]\nsheet.curve_v: ["{V_NEW}"]\n')
    names.load_approved(f)
    facts = parse_curve_report(curves)
    assert len({x.record_key for x in facts if x.record_type == "h_curve"}) == 100
    assert names.fingerprint()  # the parse cache is keyed by the approved names


# ---- in the pipeline ----

@pytest.fixture
def renamed_folder(sample, tmp_path):
    src = find(sample, "Curve Reports*.xlsx")
    rename_sheets(src, tmp_path / "pkg" / src.name, {"HCR Data": H_NEW, "VCR DATA": V_NEW})
    return tmp_path / "pkg"


def test_pipeline_without_key_lists_what_is_missing(renamed_folder, tmp_path, monkeypatch):
    from dpr_ingest import llm as L
    from dpr_ingest.pipeline import run
    monkeypatch.setattr(L, "get_llm", lambda: None)
    cov = run(renamed_folder, tmp_path / "p.db", out_dir=tmp_path / "out", use_llm=True)
    miss = {(m["record_type"], m["name_key"]) for m in cov["extra"]["missing_expected"]} if "extra" in cov else \
        {(m["record_type"], m["name_key"]) for m in cov["missing_expected"]}
    assert {("h_curve", "sheet.curve_h"), ("v_curve", "sheet.curve_v")} <= miss


def test_pipeline_with_model_recovers_and_records_the_suggestion(renamed_folder, tmp_path, monkeypatch):
    from dpr_ingest import llm as L
    from dpr_ingest.pipeline import run
    from dpr_ingest.store import Store

    def pick(p):
        if "looks for:" not in p:
            return {}
        what = p.lower().split("looks for:")[1][:200]
        target = H_NEW if "horizontal" in what else V_NEW if "vertical" in what else None
        return {"candidate": number_of(p, target) if target else None, "reason": "the curve sheet"}
    monkeypatch.setattr(L, "get_llm", lambda: FakeLLM(pick))
    run(renamed_folder, tmp_path / "p.db", out_dir=tmp_path / "out", use_llm=True)
    st = Store(tmp_path / "p.db")
    hc = st.facts("h_curve")
    assert hc and all(f["reason"].startswith("via_alias:sheet.curve_h=") for f in hc)
    assert all(f["verification"] == "needs_check" for f in hc)
    rows = {r["key"]: r for r in st.query("SELECT * FROM alias_suggestions")}
    assert rows["sheet.curve_h"]["label"] == H_NEW and rows["sheet.curve_h"]["status"] == "suggested"


# ---- dashboard: the officer sees and approves suggested names ----

def test_dashboard_lists_and_approves_a_suggested_name(dash):
    import sqlite3
    import yaml
    c, app, pid = dash
    p = app.project(pid)
    con = sqlite3.connect(p["package_db"])
    con.execute("INSERT INTO alias_suggestions(key,label,record_type,file_id,file_name,doc_type,status,facts_found,"
                "reason) VALUES('sheet.curve_h','Horizontal Alignment Report','h_curve','f1','Curves.xlsx',"
                "'curve_report','suggested',100,'this sheet lists the curves')")
    con.commit()
    sid = con.execute("SELECT MAX(id) FROM alias_suggestions").fetchone()[0]
    con.close()
    names_file = Path(p["folder"]) / "approved_names.yaml"
    names_file.unlink(missing_ok=True)
    try:
        page = c.get("/project").text
        assert "Horizontal Alignment Report" in page and "Approve" in page
        r = c.post("/project/names/approve", data={"project_id": str(pid), "suggestion_id": str(sid), "reason": ""},
                   follow_redirects=False)
        assert r.status_code == 400  # a reason is required
        r = c.post("/project/names/approve", data={"project_id": str(pid), "suggestion_id": str(sid),
                                                   "reason": "checked the sheet: it is the curve list"},
                   follow_redirects=False)
        assert r.status_code == 303
        assert yaml.safe_load(names_file.read_text()) == {"sheet.curve_h": ["Horizontal Alignment Report"]}
        hist = app.settings_history(pid)
        assert any(h["key"] == "name:sheet.curve_h" and h["author"] == "S. Agrawal" for h in hist)
        r = c.post("/project/names/approve", data={"project_id": str(pid), "suggestion_id": "999999",
                                                   "reason": "x"}, follow_redirects=False)
        assert r.status_code == 404
    finally:
        names_file.unlink(missing_ok=True)
