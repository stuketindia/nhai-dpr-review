from dpr_ingest.rules.engine import findings


def first(app, pid, rule_id):
    return [f for f in findings(app, project_id=pid) if f["rule_id"] == rule_id][0]


def test_list_filters(dash):
    c, app, pid = dash
    r = c.get("/findings?severity=Critical")
    assert r.status_code == 200
    assert 'class="sev Major"' not in r.text.split('class="list"')[1].split("</div>")[0]
    r = c.get("/findings?confidence=red")
    assert "DQ-UNREAD" in r.text or "could not be read" in r.text


def test_detail_has_evidence_side_by_side(dash):
    c, app, pid = dash
    f = first(app, pid, "GEO-R-ABS")
    r = c.get(f"/findings/{f['id']}/detail")
    assert r.status_code == 200
    assert r.text.count('class="ev"') >= 2 and "/data/render?source_id=" in r.text  # drawing crop
    assert ", cell J" in r.text and "class=\"hl\"" in r.text and ", page " in r.text  # Excel cell + drawing page
    assert "Table 2.6" in r.text and "conf-note green" in r.text and "Machine-generated" in r.text


def test_decide_accept_and_edit_validation(dash):
    c, app, pid = dash
    f = first(app, pid, "GEO-R-ABS")
    r = c.post(f"/findings/{f['id']}/decide", data={"status": "accepted", "note": "checked"})
    assert r.status_code == 200 and "accepted by S. Agrawal" in r.text
    r = c.post(f"/findings/{f['id']}/decide", data={"status": "edited"})
    assert r.status_code == 400 and "edited title or message" in r.text


def test_list_page_selects_first_and_links(dash):
    c, app, pid = dash
    r = c.get("/findings")
    assert 'aria-current="true"' in r.text and "/findings?id=" in r.text
