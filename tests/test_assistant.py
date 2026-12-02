"""Officer assistant: one chat, optional tags, every answer cited to the documents.
Spec: docs/superpowers/specs/2026-12-02-officer-assistant-design.md"""
import re
import shutil

import pytest

QUOTE = "the Design Traffic is considered as 75 MSA for Main Carriageway"


class FakeLLM:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def ask_json(self, prompt: str) -> dict:
        self.prompts.append(prompt)
        return self.reply(prompt) if callable(self.reply) else self.reply


def source_no(prompt: str, needle: str, kind: str = "P") -> str:
    """The id ('P3') the prompt gave the source containing `needle`."""
    for m in re.finditer(rf"\[({kind}\d+)\][^\n]*\n(.*?)(?=\n\[[PFX]\d+\]|\Z)", prompt, re.S):
        if needle.lower() in " ".join(m.group(2).split()).lower():
            return m.group(1)
    raise AssertionError(f"{needle!r} not among the {kind} sources")


@pytest.fixture(scope="module")
def world(package_db, tmp_path_factory):
    """The sample package, a rule run, and its findings."""
    from dpr_ingest.rules.appdb import AppDB
    from dpr_ingest.rules.engine import findings, run_rules
    from dpr_ingest.rules.model import load_catalogue
    from dpr_ingest.store import Store
    d = tmp_path_factory.mktemp("asst")
    db = d / "pkg.db"
    shutil.copy(package_db, db)
    app = AppDB(d / "app.db")
    app.seed_rules(load_catalogue())
    pid = app.add_project("NH-753B", d, db)
    run_rules(app, pid, "test")
    return {"st": Store(db), "findings": findings(app, project_id=pid), "catalogue": load_catalogue(), "app": app,
            "pid": pid}


def _scope(w, *tags):
    from dpr_ingest.assistant import Scope
    return Scope.parse(list(tags), w["st"], w["findings"], w["catalogue"])


def test_general_question_finds_passage_and_fact(world):
    from dpr_ingest.assistant import retrieve
    ev = retrieve(world["st"], world["findings"], world["catalogue"], "What is the design traffic in MSA?",
                  _scope(world))
    assert any("75 MSA" in p["text"] and p["doc_type"] == "pavement_report" for p in ev.passages)
    assert any(f["field"] == "design_traffic_msa" and f["value_raw"] == "75" for f in ev.facts)


def test_document_tag_limits_passages(world):
    from dpr_ingest.assistant import retrieve
    tr = world["st"].query("SELECT file_id FROM files WHERE doc_type='traffic_report'")[0]["file_id"]
    ev = retrieve(world["st"], world["findings"], world["catalogue"], "What is the design traffic in MSA?",
                  _scope(world, f"doc:{tr}"))
    assert ev.passages and {p["file_id"] for p in ev.passages} == {tr}
    assert all(f["file_id"] == tr for f in ev.facts)


def test_check_tag_brings_its_findings_and_clause(world):
    from dpr_ingest.assistant import retrieve
    ev = retrieve(world["st"], world["findings"], world["catalogue"], "Why is this flagged?",
                  _scope(world, "check:COST-FOREIGN-CHAINAGE"))
    assert ev.findings and {f["rule_id"] for f in ev.findings} == {"COST-FOREIGN-CHAINAGE"}
    assert any("project" in c.lower() for c in ev.clauses)


def test_group_tag_keeps_to_its_rules(world):
    from dpr_ingest.assistant import retrieve
    ev = retrieve(world["st"], world["findings"], world["catalogue"], "What is wrong with the costs?",
                  _scope(world, "group:BOQ"))
    assert ev.findings and all(f["category"] == "BOQ" for f in ev.findings)


def test_finding_tag_brings_its_evidence_facts(world):
    from dpr_ingest.assistant import retrieve
    f = next(f for f in world["findings"] if f["rule_id"] == "COST-MR-WORKBOOK")
    ev = retrieve(world["st"], world["findings"], world["catalogue"], "Explain this", _scope(world, f"finding:{f['id']}"))
    assert [x["id"] for x in ev.findings] == [f["id"]]
    assert set(f["fact_ids"]) & {x["id"] for x in ev.facts}


def test_no_key_answers_with_sources_only(world):
    from dpr_ingest.assistant import answer
    r = answer(world["st"], None, world["findings"], world["catalogue"], "What is the design traffic in MSA?",
               _scope(world))
    assert r.status == "sources_only" and r.evidence.passages and r.citations == []


def test_verified_quote_kept_and_made_up_quote_dropped(world):
    from dpr_ingest.assistant import answer

    def reply(prompt):
        p = source_no(prompt, QUOTE)
        f = source_no(prompt, "design_traffic_msa", "F")
        return {"answer": f"The design traffic is 75 MSA [{p}] [{f}]. The road also has a tunnel [P99].",
                "citations": [{"id": p, "quote": QUOTE}, {"id": "P99", "quote": "a tunnel of two kilometres length"}],
                "not_found": False}
    llm = FakeLLM(reply)
    r = answer(world["st"], llm, world["findings"], world["catalogue"], "What is the design traffic in MSA?",
               _scope(world))
    assert r.status == "partly"
    assert "[P99]" not in r.text and "75 MSA" in r.text
    kinds = {c["kind"] for c in r.citations}
    assert kinds == {"passage", "fact"}
    p = next(c for c in r.citations if c["kind"] == "passage")
    assert p["quote"] == QUOTE and p["page"] == 32 and p["bbox"]


def test_slide_quote_checked_against_the_slide(world):
    """A deck's pages in PyMuPDF are not its slides: a slide quote is checked against the slide's own text."""
    from dpr_ingest.assistant import answer
    q = "Environmental Clearance (EC) is required only for highway projects exceeding 100 km in length"

    def reply(prompt):
        p = source_no(prompt, q)
        return {"answer": f"EC is needed only above 100 km [{p}].", "citations": [{"id": p, "quote": q}],
                "not_found": False}
    deck = world["st"].query("SELECT file_id FROM files WHERE doc_type='presentation'")[0]["file_id"]
    r = answer(world["st"], FakeLLM(reply), world["findings"], world["catalogue"],
               "When is environmental clearance required?", _scope(world, f"doc:{deck}"))
    assert r.status == "answered" and r.citations[0]["slide"] and r.citations[0]["page"] == 13


def test_quote_not_on_the_page_is_dropped(world):
    from dpr_ingest.assistant import answer

    def reply(prompt):
        p = source_no(prompt, QUOTE)
        return {"answer": f"The design traffic is 120 MSA [{p}].",
                "citations": [{"id": p, "quote": "the Design Traffic is considered as 120 MSA for Main Carriageway"}],
                "not_found": False}
    r = answer(world["st"], FakeLLM(reply), world["findings"], world["catalogue"], "What is the design traffic?",
               _scope(world))
    assert r.status == "not_found" and r.citations == []


def test_model_saying_not_found(world):
    from dpr_ingest.assistant import answer
    r = answer(world["st"], FakeLLM({"answer": "Not found in the documents.", "citations": [], "not_found": True}),
               world["findings"], world["catalogue"], "What is the toll rate for cars?", _scope(world))
    assert r.status == "not_found"


def test_sources_are_data_and_history_is_context(world):
    from dpr_ingest.assistant import answer
    llm = FakeLLM({"answer": "Not found in the documents.", "citations": [], "not_found": True})
    answer(world["st"], llm, world["findings"], world["catalogue"], "What is the design traffic in MSA?",
           _scope(world), history=[("What is the project length?", "56.23 km [F1]")])
    pr = llm.prompts[0]
    m = re.search(r"<<<SOURCES-(\w+)\n(.*)SOURCES-\1>>>", pr, re.S)
    assert m and "75 MSA" in m.group(2)
    assert "What is the project length?" in pr.split("<<<SOURCES-")[0]   # history sits outside the sources


def test_bad_reply_shapes_never_crash(world):
    from dpr_ingest.assistant import answer
    for bad in (None, [], "text", {"answer": 5}, {"answer": "x [P1]", "citations": "P1"},
                {"answer": "x [P1]", "citations": [{"id": 1, "quote": None}]}):
        r = answer(world["st"], FakeLLM(bad), world["findings"], world["catalogue"], "design traffic", _scope(world))
        assert r.status in ("not_found", "sources_only") and r.citations == []


def test_unknown_tags_are_ignored(world):
    s = _scope(world, "doc:nope", "check:NO-SUCH", "finding:999999", "weird")
    assert s.labels == []


# ---------------------------------------------------------------- web

@pytest.fixture
def client(dash, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return dash


def test_assistant_page_and_ask_without_key(client):
    c, app, pid = client
    assert c.get("/assistant").status_code == 200
    r = c.post("/assistant/ask", data={"question": "What is the design traffic in MSA?", "tags": ""},
               follow_redirects=True)
    assert r.status_code == 200 and "GEMINI_API_KEY" in r.text
    assert "design_traffic_msa = <b>75</b>" in r.text          # the verified fact, with a link to its source


def test_tag_preset_from_a_finding_and_clear(client):
    c, app, pid = client
    from dpr_ingest.rules.engine import findings
    f = findings(app, project_id=pid)[0]
    r = c.get(f"/assistant?tag=finding:{f['id']}")
    assert r.status_code == 200 and f'class="tag-chip" data-tag="finding:{f["id"]}"' in r.text
    assert f'name="tags" id="tags" value="finding:{f["id"]}"' in r.text
    r = c.post("/assistant/ask", data={"question": "Explain", "tags": f"finding:{f['id']}"}, follow_redirects=True)
    assert f'value="finding:{f["id"]}"' in r.text                    # the tag stays on for the next question
    assert c.post("/assistant/clear", follow_redirects=True).status_code == 200
    assert "Explain" not in c.get("/assistant").text


def test_area_render_refuses_unknown_file(client):
    c, app, pid = client
    assert c.get("/data/area?file_id=nope&page=1&x0=0&y0=0&x1=10&y1=10").status_code == 404
