import io
import time
import zipfile

from conftest import find


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_upload_zip_creates_project_and_runs_rules(dash, sample):
    c, app, pid = dash
    sched_d = find(sample, "Schedule D*.pdf").read_bytes()
    r = c.post("/project/upload", data={"name": "Test package"},
               files={"files": ("pkg.zip", _zip({"pkg/Schedule D (NH-753B).pdf": sched_d}), "application/zip")},
               follow_redirects=False)
    assert r.status_code == 303
    job = r.headers["location"].rsplit("=", 1)[-1]
    for _ in range(120):
        s = c.get(f"/project/status/{job}").json()
        if s["done"] or s["error"]:
            break
        time.sleep(1)
    assert s["done"] and not s["error"], s
    proj = next(p for p in app.projects() if p["name"] == "Test package")
    assert proj["project_id"] != pid
    rows = app.q("SELECT COUNT(*) n FROM runs WHERE project_id=?", (proj["project_id"],))
    assert rows[0]["n"] >= 1
    assert any(f["rule_id"] == "COMP-DOCS" for f in app.q("SELECT rule_id FROM findings WHERE project_id=?",
                                                           (proj["project_id"],)))


def test_zip_slip_refused(dash, tmp_path):
    c, app, pid = dash
    before = len(app.projects())
    r = c.post("/project/upload", data={"name": "evil"},
               files={"files": ("e.zip", _zip({"../../evil.txt": b"x"}), "application/zip")})
    assert r.status_code == 400 and "unsafe" in r.text.lower()
    assert len(app.projects()) == before
    assert not (tmp_path / "evil.txt").exists()


def test_settings_need_reason(dash):
    c, app, pid = dash
    r = c.post("/project/settings", data={"terrain": "mountainous", "reason": ""})
    assert r.status_code == 400
    r = c.post("/project/settings", data={"terrain": "mountainous", "ruling_speed": "60", "min_speed": "40",
                                          "limit_from": "116.67", "limit_to": "172.9", "reason": "hill stretch"},
               follow_redirects=False)
    assert r.status_code == 303 and app.get_settings(pid)["terrain"] == "mountainous"


def test_export_downloads(dash):
    c, _, _ = dash
    assert c.get("/export").status_code == 200
    r = c.get("/export/letter.docx")
    assert r.status_code == 200 and "wordprocessingml" in r.headers["content-type"]
    r = c.get("/export/register.xlsx")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]


def test_search_page(dash):
    c, _, _ = dash
    r = c.get("/search?q=130%2B250")
    assert r.status_code == 200 and "Schedule B" in r.text
    assert c.get("/search").status_code == 200


def test_switch_project(dash, tmp_path):
    c, app, pid = dash
    other = app.add_project("Other", tmp_path, tmp_path / "none.db")
    c.post("/project/switch", data={"project_id": str(pid)})
    assert app.current_project()["project_id"] == pid


def test_settings_reject_bad_numbers(dash):
    c, app, pid = dash
    base = {"terrain": "plain_rolling", "ruling_speed": "100", "min_speed": "80", "reason": "x"}
    for over in ({"limit_from": "inf", "limit_to": "172.9"}, {"limit_from": "172.9", "limit_to": "116.67"},
                 {"terrain": "lunar"}, {"ruling_speed": "1e309"}, {"min_speed": "-5"}):
        r = c.post("/project/settings", data={**base, "limit_from": "116.67", "limit_to": "172.9", **over})
        assert r.status_code == 400, over
    assert app.get_settings(pid)["limits_km"] == [116.67, 172.9]


def test_project_folders_unique():
    from pathlib import Path
    import tempfile
    from dpr_ingest.web.routes_project import new_project_folder
    out = Path(tempfile.mkdtemp())
    a, b = new_project_folder(out, "Same"), new_project_folder(out, "Same")
    assert a != b and a.exists() and b.exists()


def test_upload_budget_spans_all_archives(tmp_path, monkeypatch):
    import dpr_ingest.web.routes_project as rp
    monkeypatch.setattr(rp, "MAX_UPLOAD_BYTES", 100)
    budget = rp.Budget()
    z1 = zipfile.ZipFile(io.BytesIO(_zip({"a.pdf": b"x" * 60})))
    z2 = zipfile.ZipFile(io.BytesIO(_zip({"b.pdf": b"x" * 60})))
    rp.safe_extract(z1, tmp_path, budget)
    import pytest
    with pytest.raises(rp.UnsafeArchive):
        rp.safe_extract(z2, tmp_path, budget)


def test_upload_does_not_switch_project_and_ai_is_explicit(dash, sample, monkeypatch):
    import dpr_ingest.pipeline as P
    seen = {}
    real = P.run
    def spy(*a, **kw):
        seen["use_llm"] = kw.get("use_llm")
        return real(*a, **kw)
    monkeypatch.setattr(P, "run", spy)
    c, app, pid = dash
    sched_d = find(sample, "Schedule D*.pdf").read_bytes()
    r = c.post("/project/upload", data={"name": "Second"}, files={"files": ("d.pdf", sched_d, "application/pdf")},
               follow_redirects=False)
    job = r.headers["location"].rsplit("=", 1)[-1]
    for _ in range(120):
        s = c.get(f"/project/status/{job}").json()
        if s["done"] or s["error"]:
            break
        time.sleep(1)
    assert s["done"] and seen["use_llm"] is False  # AI only when the officer ticks it
    assert app.current_project()["project_id"] == pid  # the officer's current project is not switched under them
    assert any(p["name"] == "Second" for p in app.projects())


def test_settings_post_checks_project(dash, tmp_path):
    c, app, pid = dash
    other = app.add_project("Other", tmp_path, tmp_path / "x.db")  # becomes current
    r = c.post("/project/settings", data={"project_id": str(pid), "terrain": "steep", "reason": "x",
                                          "limit_from": "116.67", "limit_to": "172.9"})
    assert r.status_code == 409 and app.get_settings(pid)["terrain"] == "plain_rolling"
