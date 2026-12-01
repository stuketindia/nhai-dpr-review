import pytest
from dpr_ingest.pipeline import run
from dpr_ingest.store import Store


@pytest.fixture(scope="module")
def result(sample, tmp_path_factory, monkeypatch_module):
    monkeypatch_module.delenv("GEMINI_API_KEY", raising=False)
    out = tmp_path_factory.mktemp("run")
    cov = run(sample, out / "nh.db", out_dir=out)
    return cov, Store(out / "nh.db"), out


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def count(st, table):
    return st.query(f"SELECT COUNT(*) n FROM {table}")[0]["n"]


def test_pipeline_runs_without_key(result):
    cov, st, out = result
    assert cov["llm"] == "skipped_no_key"
    assert set(cov["missing_required"]) == {"drainage_report", "engineering_report", "geotech_report", "field_data_volume"}
    assert count(st, "structures") >= 3 and count(st, "h_curves") >= 30
    assert count(st, "tcs_segments") >= 28 and count(st, "boq_items") >= 20
    assert st.query("SELECT COUNT(*) n FROM facts WHERE verification='failed'")[0]["n"] == 0
    assert (out / "coverage.json").exists() and (out / "coverage.md").exists()


def test_every_fact_has_a_source(result):
    _, st, _ = result
    assert st.query("SELECT COUNT(*) n FROM facts f WHERE NOT EXISTS (SELECT 1 FROM sources s WHERE s.fact_id=f.id)")[0]["n"] == 0


def test_chunks_and_links_present(result):
    cov, st, _ = result
    assert count(st, "chunks") > 500 and count(st, "links") > 0
    assert cov["unreadable_pages"]  # picture pages listed because OCR was skipped


def test_rerun_uses_cache(sample, result, monkeypatch):
    """On a re-run with unchanged files no parser runs: every file's values come from the cache.
    (A wall-clock limit was flaky: re-verifying ~12,500 values at their source still takes time, by design.)"""
    import dpr_ingest.pipeline as P
    _, _, out = result
    def boom(fi):
        raise AssertionError(f"parser called for {fi.name} despite the cache")
    monkeypatch.setattr(P, "PARSERS", {k: boom for k in P.PARSERS})
    monkeypatch.setattr(P, "chunks", lambda fi, *a, **k: (_ for _ in ()).throw(AssertionError("chunks re-read")))
    cov = run(sample, out / "nh2.db", out_dir=out, use_llm=False)
    assert cov["rows_by_table"]["structures"] >= 3


class BrokenLLM:
    """Simulates Gemini failing mid-run (429/500) and returning junk."""
    def extract_claims(self, text, hint):
        raise RuntimeError("429 RESOURCE_EXHAUSTED")

    def ocr_page(self, png):
        raise RuntimeError("500 INTERNAL")

    def agent_step(self, prompt, history):
        raise RuntimeError("503 UNAVAILABLE")


def test_llm_errors_do_not_break_the_run(sample, tmp_path_factory, monkeypatch):
    import dpr_ingest.pipeline as P
    from dpr_ingest.agent.runner import run_agent
    monkeypatch.setattr(P.L, "get_llm", lambda: BrokenLLM())
    out = tmp_path_factory.getbasetemp() / "run0"  # reuse the parse cache from the first run
    cov = run(sample, out / "broken.db", out_dir=out, agent=run_agent)
    assert cov["llm"] == "partial_error"
    st = Store(out / "broken.db")
    assert count(st, "structures") >= 3 and (out / "coverage.md").exists()
    assert st.query("SELECT COUNT(*) n FROM run_log WHERE step='llm' AND status='error'")[0]["n"] >= 1


def test_non_dict_claims_are_rejected(sample):
    from conftest import find
    from dpr_ingest import llm as L
    from dpr_ingest.inventory import inspect
    from dpr_ingest.parsers.pdf_text import chunks
    fi = inspect(find(sample, "*Main Report*.pdf"))
    ch = next(chunks(fi))
    facts, rej = L.claims_to_facts(ch, ["just a string", 42], fi)
    assert facts == [] and [r["reason"] for r in rej] == ["bad_claim_shape", "bad_claim_shape"]
