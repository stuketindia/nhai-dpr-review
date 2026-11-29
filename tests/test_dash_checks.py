import io
import re

import openpyxl
from dpr_ingest.rules.engine import outcomes


def test_checks_screen_lists_every_rule_with_outcome(dash):
    c, app, pid = dash
    r = c.get("/checks")
    assert r.status_code == 200
    outs = outcomes(app, project_id=pid)
    assert len(outs) == len(app.current_rules())
    for o in outs:
        assert o["rule_id"] in r.text
    assert "Not automated yet" in r.text and 'data-conf="red"' in r.text
    assert re.search(r'<b>\d+</b> checked fully', r.text)


def test_checks_screen_filters_by_confidence(dash):
    c, app, pid = dash
    r = c.get("/checks?confidence=red")
    reds = [o["rule_id"] for o in outcomes(app, project_id=pid) if o["confidence"] == "red"]
    greens = [o["rule_id"] for o in outcomes(app, project_id=pid) if o["confidence"] == "green"]
    assert all(x in r.text for x in reds) and not any(f">{g}<" in r.text for g in greens)


def test_overview_shows_checks_panel(dash):
    c, app, pid = dash
    r = c.get("/")
    n = len(outcomes(app, project_id=pid))
    assert f"{n} checks" in r.text and 'href="/checks' in r.text


def test_register_has_checks_sheet(dash):
    c, app, pid = dash
    r = c.get("/export/register.xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb["Checks performed"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(rows) == len(outcomes(app, project_id=pid))
    assert {"green", "orange", "red"} >= {row[3] for row in rows}


def test_bootstrap_reruns_when_catalogue_changes(tmp_path, package_db):
    from dpr_ingest.rules.appdb import AppDB
    from dpr_ingest.rules.engine import latest_run
    from dpr_ingest.rules.model import load_catalogue
    from dpr_ingest.web.app import bootstrap
    import shutil
    out = tmp_path / "out"; out.mkdir()
    shutil.copy(package_db, out / "nh753b.db")
    app = AppDB(out / "app.db")
    app.seed_rules(load_catalogue()[:5])  # an app DB from before the catalogue grew
    pid = app.add_project("NH-753B", out, out / "nh753b.db")
    before = app.q("SELECT COUNT(*) n FROM runs")[0]["n"]
    bootstrap(out / "app.db", out)
    app = AppDB(out / "app.db")
    assert app.q("SELECT COUNT(*) n FROM runs")[0]["n"] == before + 1
    assert len(outcomes(app, project_id=pid)) == len(load_catalogue())
    bootstrap(out / "app.db", out)  # nothing changed: no extra run
    assert app.q("SELECT COUNT(*) n FROM runs")[0]["n"] == before + 1 and latest_run(app, pid)
