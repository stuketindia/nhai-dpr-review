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
