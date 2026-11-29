from pathlib import Path

import pytest
from dpr_ingest.rules.model import CATALOGUE, Rule, flat_columns, load_catalogue


@pytest.fixture(scope="module")
def rules():
    return load_catalogue(CATALOGUE)


def test_catalogue_loads(rules):
    ids = [r.rule_id for r in rules]
    assert 27 <= len(rules) <= 30 and len(ids) == len(set(ids))
    by = {r.rule_id: r for r in rules}
    assert by["GEO-VC-MINLEN"].enabled is False
    r = by["GEO-R-ABS"]
    assert r.params["limit"] == 250 and r.severity == "Critical" and "Table 2.6" in r.clause
    assert by["STR-VUP-VC"].params["limit"] == 5.5 and by["GEO-K-SAG"].params["tolerance"] == 0.05


def test_every_rule_valid_against_real_tables(rules):
    cols = flat_columns()
    for r in rules:
        assert r.validate_params(cols) == [], r.rule_id


def test_bad_field_reported():
    r = Rule(rule_id="T-X", enabled=True, check_type="threshold", title="t", category="Geometry",
             severity="Minor", clause="c", suggested_fix="f", message_template="m",
             params={"table": "h_curves", "field": "nope", "op": ">=", "limit": 1})
    errs = r.validate_params(flat_columns())
    assert errs and "nope" in errs[0]


def test_bad_limit_and_id():
    with pytest.raises(ValueError):
        Rule(rule_id="bad id", enabled=True, check_type="threshold", title="t", category="Geometry",
             severity="Minor", clause="c", suggested_fix="f", message_template="m", params={})
    r = Rule(rule_id="T-Y", enabled=True, check_type="threshold", title="t", category="Geometry",
             severity="Minor", clause="c", suggested_fix="f", message_template="m",
             params={"table": "h_curves", "field": "radius_m", "op": ">=", "limit": "abc"})
    assert any("limit" in e for e in r.validate_params(flat_columns()))


def _mk(**kw):
    base = dict(rule_id="T-Z", enabled=True, check_type="threshold", title="t", category="Geometry", severity="Minor",
                clause="c", suggested_fix="f", message_template="value {value}",
                params={"table": "h_curves", "field": "radius_m", "op": ">=", "limit": 1})
    base.update(kw)
    return Rule(**base)


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "  JavaScript:alert(1)", "ftp://x"])
def test_clause_source_must_be_http(url):
    with pytest.raises(ValueError):
        _mk(clause_source=url)


def test_clause_source_ok():
    assert _mk(clause_source="https://law.resource.org/x.pdf").clause_source.startswith("https://")
    assert _mk(clause_source="").clause_source == ""


@pytest.mark.parametrize("tpl", ["{value.__class__}", "{value[0]}", "{value:>999999999}", "{0}", "{value!r:{x}}"])
def test_message_template_restricted(tpl):
    with pytest.raises(ValueError):
        _mk(message_template=tpl)


def test_message_template_ok():
    assert _mk(message_template="Radius {value} m < {limit} m at {chainage}; {value:.1f}").message_template


def test_render_message_never_raises():
    from dpr_ingest.rules.checks import Hit
    from dpr_ingest.rules.engine import render_message
    r = _mk(message_template="{value:.1f} m")
    assert render_message(r, Hit(record_keys=["k"], values={"value": "not a number"})) == "{value:.1f} m"
