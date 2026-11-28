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
    assert cov["missing_required"] == []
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


def test_rerun_uses_cache(sample, result):
    import time
    _, _, out = result
    t = time.time()
    run(sample, out / "nh2.db", out_dir=out, use_llm=False)
    assert time.time() - t < 60
