import pytest
from dpr_ingest.rules.appdb import AppDB
from dpr_ingest.rules.model import load_catalogue


@pytest.fixture
def app(tmp_path):
    a = AppDB(tmp_path / "app.db")
    a.seed_rules(load_catalogue())
    return a


def test_seed_once(app):
    n = len(app.current_rules())
    app.seed_rules(load_catalogue())
    assert len(app.current_rules()) == n == len(load_catalogue())
    assert len(app.current_rules(enabled_only=True)) == n - 1  # GEO-VC-MINLEN ships off


def test_save_rule_versions(app):
    r = app.rule("GEO-R-ABS")
    v2 = r.model_copy(update={"params": {**r.params, "limit": 230}})
    assert app.save_rule(v2, author="S. Agrawal", reason="test loosening") == 2
    assert app.rule("GEO-R-ABS").params["limit"] == 230 and app.rule("GEO-R-ABS").version == 2
    assert app.rule("GEO-R-ABS", version=1).params["limit"] == 250
    hist = app.rule_history("GEO-R-ABS")
    assert [h["version"] for h in hist] == [2, 1] and hist[0]["author"] == "S. Agrawal"
    assert hist[0]["reason"] == "test loosening"


def test_reason_required(app):
    r = app.rule("GEO-R-ABS")
    for author, reason in (("A", "  "), ("", "why")):
        with pytest.raises(ValueError):
            app.save_rule(r, author=author, reason=reason)
    assert app.rule("GEO-R-ABS").version == 1


def test_yaml_roundtrip(app):
    text = app.export_yaml()
    assert app.import_yaml(text, author="A", reason="re-import") == []
    changed = app.import_yaml(text.replace("limit: 250", "limit: 240", 1), author="A", reason="edit via yaml")
    assert changed == ["GEO-R-ABS"] and app.rule("GEO-R-ABS").params["limit"] == 240


def test_projects_and_settings(app, tmp_path):
    p1 = app.add_project("NH-753B", tmp_path / "a", tmp_path / "a.db")
    p2 = app.add_project("Other", tmp_path / "b", tmp_path / "b.db")
    assert app.current_project()["project_id"] == p2
    app.set_current(p1)
    assert app.current_project()["name"] == "NH-753B"
    s = app.get_settings(p1)
    assert s["terrain"] == "plain_rolling" and s["ruling_speed"] == 100
    with pytest.raises(ValueError):
        app.save_setting(p1, "terrain", "mountainous", author="A", reason="")
    app.save_setting(p1, "terrain", "mountainous", author="A", reason="hill section")
    assert app.get_settings(p1)["terrain"] == "mountainous"


def test_import_validates_params(app):
    bad = app.export_yaml().replace("table: h_curves", 'table: h_curves" UNION SELECT * FROM rules --', 1)
    with pytest.raises(ValueError):
        app.import_yaml(bad, author="A", reason="x")
    assert app.rule("GEO-R-ABS").version == 1


def test_unknown_table_refused_at_query(tmp_path):
    from dpr_ingest.rules.checks import _rows
    from dpr_ingest.store import Store
    st = Store(tmp_path / "p.db"); st.init_schema(); st.build_flat_tables()
    with pytest.raises(ValueError):
        _rows(st, 'h_curves" UNION SELECT * FROM facts --')
    assert _rows(st, "h_curves") == []
