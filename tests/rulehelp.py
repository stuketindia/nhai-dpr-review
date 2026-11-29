"""Tiny builders for synthetic package stores used by rule tests."""
from dpr_ingest.models import ChainageSystem, DocType, Fact, Method, Source, Verification
from dpr_ingest.rules.model import Rule
from dpr_ingest.store import Store


def store(tmp_path, name="p.db"):
    st = Store(tmp_path / name)
    st.init_schema()
    return st


def add(st, doc, key, rtype, reason="", raw=None, ver=Verification.verified, **fields):
    for fld, val in fields.items():
        st.add_fact(Fact(record_type=rtype, record_key=key, field=fld,
                         value_raw=str(val) if raw is None else raw, value_norm=val,
                         sources=[Source(file_id=doc, file_name=f"{doc}.pdf", doc_type=DocType(doc), page=1,
                                         bbox=(0, 0, 10, 10))],
                         method=Method.table_parse, verification=ver, reason=reason,
                         chainage_system=ChainageSystem.design if fld.endswith("_km") else None, extractor_ver="t"))


def rule(rule_id="T-1", check_type="threshold", severity="Major", category="Geometry", **params):
    return Rule(rule_id=rule_id, enabled=True, check_type=check_type, title="t", category=category,
                severity=severity, clause="c", suggested_fix="f", message_template="value {value} limit {limit}",
                params=params)


SETTINGS = {"terrain": "plain_rolling", "ruling_speed": 100, "min_speed": 80, "limits_km": [116.67, 172.9]}
