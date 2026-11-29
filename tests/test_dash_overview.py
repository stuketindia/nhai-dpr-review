import re

from dpr_ingest.rules.engine import findings


def test_overview_counts_and_strip(dash):
    c, app, pid = dash
    r = c.get("/")
    assert r.status_code == 200
    fs = findings(app, project_id=pid)
    crit = sum(1 for f in fs if f["severity"] == "Critical" and f["status"] == "open")
    assert re.search(rf'data-sev="Critical".*?<b>{crit}</b>', r.text, re.S), "critical count shown"
    assert "<svg" in r.text and 'class="road"' in r.text
    assert "/findings?" in r.text and "NH-753B" in r.text


def test_name_prompt_without_cookie(dash):
    c, app, pid = dash
    c.cookies.clear()
    r = c.get("/")
    assert r.status_code == 200 and 'name="officer"' in r.text
    r = c.post("/officer", data={"officer": "R. Rao", "next": "/"}, follow_redirects=False)
    assert r.status_code == 303 and "officer" in r.headers.get("set-cookie", "")


def test_data_viewer_mounted(dash):
    c, _, _ = dash
    assert c.get("/data/table/structures").status_code == 200


def test_static_served_offline(dash):
    c, _, _ = dash
    r = c.get("/")
    assert "http://" not in r.text.split("<body")[0] and "https://" not in r.text.split("<body")[0]
    assert c.get("/static/app.css").status_code == 200 and c.get("/static/app.js").status_code == 200


def test_overview_shows_confidence_split(dash):
    c, app, pid = dash
    r = c.get("/")
    fs = findings(app, project_id=pid)
    for level in ("green", "orange", "red"):
        n = sum(1 for f in fs if f["confidence"] == level and f["status"] == "open")
        assert re.search(rf'data-conf="{level}".*?<b>{n}</b>', r.text, re.S), level
    assert "/findings?confidence=red" in r.text
