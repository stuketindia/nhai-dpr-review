import io
import re
import shutil

import docx
from fastapi.testclient import TestClient
from dpr_ingest.rules.engine import findings
from dpr_ingest.web.app import bootstrap, create_dashboard


def test_e2e_demo_path(package_db, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    shutil.copy(package_db, out / "nh753b.db")
    bootstrap(out / "app.db", out)                      # first start: registers NH-753B, seeds, runs rules
    web = create_dashboard(out / "app.db", out)
    c = TestClient(web)
    c.post("/officer", data={"officer": "R. Rao, DGM (Tech)", "next": "/"})
    c.cookies.set("officer", "R. Rao, DGM (Tech)")
    app = web.state.ctx.app

    home = c.get("/").text
    crit = int(re.search(r'data-sev="Critical".*?<b>(\d+)</b>', home, re.S).group(1))
    assert crit >= 4

    radius = [f for f in findings(app) if f["rule_id"] == "GEO-R-ABS"]
    assert len(radius) == 4 and radius[0]["confidence"] == "green"
    assert c.post(f"/findings/{radius[0]['id']}/decide", data={"status": "accepted", "note": "confirmed"}).status_code == 200

    letter = "\n".join(p.text for p in docx.Document(io.BytesIO(c.get("/export/letter.docx").content)).paragraphs)
    assert "Horizontal curve radius below absolute minimum" in letter and "IRC:SP:84-2019 Table 2.6" in letter

    rule = app.rule("GEO-R-ABS")
    form = {"title": rule.title, "severity": rule.severity, "category": rule.category, "enabled": "on",
            "clause": rule.clause, "clause_source": rule.clause_source, "clause_page": rule.clause_page,
            "suggested_fix": rule.suggested_fix, "message_template": rule.message_template,
            "reason": "SP:73 table accepted for this stretch (demo)", "p.table": "h_curves", "p.field": "radius_m",
            "p.op": ">=", "p.limit": "230", "p.tolerance": "0", "p.unit": "m",
            "cond_field": ["setting.terrain"], "cond_op": ["="], "cond_value": ["plain_rolling"]}
    assert c.post("/rules/GEO-R-ABS", data=form, follow_redirects=False).status_code == 303
    assert [f for f in findings(app) if f["rule_id"] == "GEO-R-ABS"] == []
    letter2 = "\n".join(p.text for p in docx.Document(io.BytesIO(c.get("/export/letter.docx").content)).paragraphs)
    assert "Horizontal curve radius below absolute minimum" not in letter2
    hist = c.get("/rules/GEO-R-ABS").text
    assert "SP:73 table accepted" in hist and "R. Rao" in hist
