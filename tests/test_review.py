import json
import shutil

import pytest
from dpr_ingest.rules.appdb import AppDB
from dpr_ingest.rules.engine import findings, run_rules
from dpr_ingest.rules.model import load_catalogue
from dpr_ingest.rules.review import decide, review_for
from dpr_ingest.store import Store


@pytest.fixture
def env(package_db, tmp_path):
    pkg = tmp_path / "pkg.db"
    shutil.copy(package_db, pkg)
    app = AppDB(tmp_path / "app.db")
    app.seed_rules(load_catalogue())
    pid = app.add_project("NH-753B", tmp_path, pkg)
    run_id = run_rules(app, pid, "test")
    return app, pid, pkg, run_id


def radius(app, run_id=None, pid=None):
    return [f for f in findings(app, run_id=run_id, project_id=pid) if f["rule_id"] == "GEO-R-ABS"]


def test_decide_and_history(env):
    app, pid, _, run_id = env
    f = radius(app, run_id)[0]
    decide(app, pid, f["fingerprint"], "accepted", officer="S. Agrawal", note="confirmed on drawing",
           evidence_hash=f["evidence_hash"])
    decide(app, pid, f["fingerprint"], "rejected", officer="R. Rao", note="radius is in a listed exception",
           evidence_hash=f["evidence_hash"])
    r = review_for(app, pid, f["fingerprint"])
    assert r["status"] == "rejected" and r["officer"] == "R. Rao"
    hist = app.q("SELECT status, officer FROM review_history WHERE fingerprint=? ORDER BY id", (f["fingerprint"],))
    assert [h["status"] for h in hist] == ["accepted", "rejected"]
    assert radius(app, run_id)[0]["status"] in ("accepted", "rejected", "open")


def test_edited_requires_text_and_officer(env):
    app, pid, _, run_id = env
    f = radius(app, run_id)[0]
    with pytest.raises(ValueError):
        decide(app, pid, f["fingerprint"], "edited", officer="A", evidence_hash=f["evidence_hash"])
    with pytest.raises(ValueError):
        decide(app, pid, f["fingerprint"], "accepted", officer=" ", evidence_hash=f["evidence_hash"])
    decide(app, pid, f["fingerprint"], "edited", officer="A", edited_message="Radius 230 m; consultant to justify.",
           evidence_hash=f["evidence_hash"])
    assert review_for(app, pid, f["fingerprint"])["edited_message"].startswith("Radius 230")


def test_review_carry_over_and_reopen(env):
    app, pid, pkg, run_id = env
    fs = radius(app, run_id)
    for f in fs[:2]:
        decide(app, pid, f["fingerprint"], "accepted", officer="A", evidence_hash=f["evidence_hash"])
    run2 = run_rules(app, pid, "rerun, same data")
    st2 = {f["fingerprint"]: f["status"] for f in radius(app, run2)}
    assert st2[fs[0]["fingerprint"]] == "accepted" and st2[fs[1]["fingerprint"]] == "accepted"
    # the consultant changes the radius of the first curve from 230 to 240 m: evidence changed -> reopen
    st = Store(pkg)
    key = sorted(k for k in fs[0]["record_keys"] if k.startswith("curve_report"))[0]
    st.db.execute("UPDATE facts SET value_norm_json=? WHERE record_key=? AND field='radius_m'", (json.dumps(240.0), key))
    st.db.commit()
    st.build_flat_tables()
    run3 = run_rules(app, pid, "rerun, changed data")
    now = {f["fingerprint"]: f for f in radius(app, run3)}
    assert now[fs[0]["fingerprint"]]["status"] == "open"
    assert "evidence changed since review" in (now[fs[0]["fingerprint"]]["note"] or "")
    assert now[fs[1]["fingerprint"]]["status"] == "accepted"
