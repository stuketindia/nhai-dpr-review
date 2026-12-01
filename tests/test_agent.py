import pytest
from conftest import find
from dpr_ingest.agent.runner import resolve, run_agent
from dpr_ingest.agent.tickets import open_tickets
from dpr_ingest.inventory import inspect
from dpr_ingest.models import ChainageSystem, Fact, Method, Source, Verification as V
from dpr_ingest.store import Store
from dpr_ingest.verify import VerifyContext, verify

BBOX = (84.74, 285.76, 127.46, 299.04)  # '130+250' on Schedule B page 11


@pytest.fixture
def env(sample, tmp_path):
    fi = inspect(find(sample, "Schedule B*.pdf"))
    st = Store(tmp_path / "a.db"); st.init_schema()
    st.add_file(fi.file_id, fi.path, fi.name, fi.doc_type.value, fi.sha256, fi.pages, 0)
    return fi, st, VerifyContext(paths={fi.file_id: fi.path}, limits=(116.67, 172.9))  # as read from the DPR


def add(fi, st, ctx, bbox, raw="130+250", norm=130.25):
    f = Fact(record_type="structure", record_key="schedule_b:VUP@130+250", field="ch_km", value_raw=raw,
             value_norm=norm, unit="km", sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type,
                                                          page=11, bbox=bbox)],
             method=Method.table_parse, chainage_system=ChainageSystem.design, extractor_ver="t")
    f = verify(f, ctx)
    return st.add_fact(f), f


def shrunk():
    x0, y0, x1, y1 = BBOX
    return (x0 + 6, y0 + 6, x1 - 6, y1 - 6)


class FakeLLM:
    def __init__(self, steps):
        self.steps = list(steps)

    def agent_step(self, prompt, history):
        return self.steps.pop(0) if self.steps else {"tool": "give_up", "args": {}, "reason": "done"}

    def ocr_page(self, png):
        return ""


def test_agent_fixes_tight_bbox(env):
    fi, st, ctx = env
    old_id, f = add(fi, st, ctx, shrunk())
    assert f.verification == V.needs_check and f.reason == "text_not_in_bbox_near"
    tickets = open_tickets(st)
    assert len(tickets) == 1
    res = resolve(tickets[0], st, ctx, llm=None)
    assert res.status == "resolved"
    new = st.fact(res.new_fact_id)
    assert new["verification"] == "verified" and new["value_raw"] == "130+250"
    assert st.fact(old_id)["superseded_by"] == res.new_fact_id
    assert st.query("SELECT COUNT(*) n FROM ticket_attempts WHERE ticket_id=?", (tickets[0].id,))[0]["n"] >= 1


def test_agent_cannot_invent(env):
    fi, st, ctx = env
    add(fi, st, ctx, shrunk())
    t = open_tickets(st)[0]
    llm = FakeLLM([{"tool": "choose", "args": {"cand_id": "made-up"}, "reason": "trust me"}] * 3)
    res = resolve(t, st, ctx, llm=llm, max_attempts=3)
    assert res.status == "unresolved" and res.new_fact_id is None
    assert st.query("SELECT COUNT(*) n FROM facts")[0]["n"] == 1
    assert st.query("SELECT COUNT(*) n FROM ticket_attempts WHERE ticket_id=?", (t.id,))[0]["n"] == 3


def test_agent_llm_choice_must_come_from_a_tool(env):
    fi, st, ctx = env
    add(fi, st, ctx, shrunk())
    t = open_tickets(st)[0]
    llm = FakeLLM([{"tool": "reread_bbox", "args": {"pad": 8}, "reason": "look wider"},
                   {"tool": "choose", "args": {"cand_id": "c1"}, "reason": "matches"}])
    res = resolve(t, st, ctx, llm=llm)
    assert res.status == "resolved" and st.fact(res.new_fact_id)["verification"] == "verified"


def test_agent_ignores_dpr_issues(env):
    fi, st, ctx = env
    add(fi, st, ctx, BBOX, raw="130+250", norm=180.0)  # out of project limits: a DPR question, not a reading one
    assert st.facts()[0]["reason"] == "out_of_project_limits"
    assert open_tickets(st) == []


def test_agent_never_edits_old_fact(env):
    fi, st, ctx = env
    old_id, _ = add(fi, st, ctx, shrunk())
    before = {k: v for k, v in st.fact(old_id).items() if k != "superseded_by"}
    run_agent(st, ctx, None)
    after = {k: v for k, v in st.fact(old_id).items() if k != "superseded_by"}
    assert before == after


def test_implausible_but_correct_reading_is_confirmed(sample, tmp_path):
    fi = inspect(find(sample, "Curve Reports*.xlsx"))
    st = Store(tmp_path / "c.db"); st.init_schema()
    st.add_file(fi.file_id, fi.path, fi.name, fi.doc_type.value, fi.sha256, None, 0)
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    flagged = [verify(f, ctx) for f in parse_curve_report(fi) if f.field == "radius_m"]
    flagged = [f for f in flagged if f.reason.startswith("implausible")][:1]
    assert flagged
    st.add_fact(flagged[0])
    summary = run_agent(st, ctx, None)
    assert summary["confirmed"] == 1 and summary["resolved"] == 0
    assert st.facts()[0]["verification"] == "needs_check"  # still a question for part 2 / the officer


def test_ticket_page_shows_attempts(env):
    from fastapi.testclient import TestClient
    from dpr_ingest.viewer.app import create_app
    fi, st, ctx = env
    add(fi, st, ctx, shrunk())
    run_agent(st, ctx, None)
    c = TestClient(create_app(st.path))
    r = c.get("/ticket/1")
    assert r.status_code == 200 and "reread_bbox" in r.text and "resolved" in r.text and "After re-read" in r.text
    assert c.get("/tickets").status_code == 200


# ---- final-review regressions: the agent may only re-locate the SAME value ----
def test_offset_bbox_never_resolves_to_a_different_word(env):
    fi, st, ctx = env
    x0, y0, x1, y1 = BBOX
    old_id, f = add(fi, st, ctx, (x0 + 18, y0, x1 + 18, y1))
    run_agent(st, ctx, None)
    for row in st.facts(include_superseded=False):
        assert row["value_raw"] == "130+250"


def test_rejection_never_becomes_another_structures_value(env):
    import json as _j
    fi, st, ctx = env
    x0, y0, x1, y1 = BBOX
    bad = Fact(record_type="structure", record_key="schedule_b:VUP@130+520", field="ch_km", value_raw="130+520",
               value_norm=130.52, sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=11,
                                                  bbox=(x0, y0 + 14, x1, y1 + 14))],
               method=Method.table_parse, chainage_system=ChainageSystem.design, extractor_ver="t")
    st.reject(fi.file_id, "ch_km", "130+520", "text_not_in_bbox", _j.loads(bad.model_dump_json()))
    run_agent(st, ctx, None)
    assert st.query("SELECT COUNT(*) n FROM facts")[0]["n"] == 0


def test_model_picking_a_neighbour_cell_is_refused(sample, tmp_path):
    fi = inspect(find(sample, "Curve Reports*.xlsx"))
    st = Store(tmp_path / "n.db"); st.init_schema()
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    from dpr_ingest.parsers.excel_curves import parse_curve_report
    f = [verify(x, ctx) for x in parse_curve_report(fi) if x.field == "radius_m"]
    st.add_fact([x for x in f if x.reason.startswith("implausible")][0])
    llm = FakeLLM([{"tool": "excel_neighbours", "args": {}, "reason": "look around"},
                   {"tool": "choose", "args": {"cand_id": "c2"}, "reason": "neighbour looks nicer"},
                   {"tool": "choose", "args": {"cand_id": "c3"}, "reason": "or this one"}])
    summary = run_agent(st, ctx, llm)
    assert summary["resolved"] == 0
    assert st.query("SELECT COUNT(*) n FROM facts")[0]["n"] == 1
