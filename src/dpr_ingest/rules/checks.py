"""The seven check types. Each reads a rule's params and the package's flat tables and returns hits.

A hit is raw evidence (record keys, fact ids, values). The engine turns hits into findings.
Missing or unreadable values never produce a compliance hit: they are left to the data-quality rule."""
from __future__ import annotations

import json
import operator
from typing import Any, Callable

from pydantic import BaseModel, Field

from ..store import Store
from .model import CheckType, Condition, Rule

CHAINAGE_COLS = ("ch_km", "hip_km", "pvi_km", "start_km", "from_km")
_OPS: dict[str, Callable[[Any, Any], bool]] = {
    "=": lambda a, b: _eq(a, b), "!=": lambda a, b: not _eq(a, b),
    "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
    "in": lambda a, b: any(_eq(a, x) for x in (b or [])), "not in": lambda a, b: not any(_eq(a, x) for x in (b or [])),
}


class Hit(BaseModel):
    record_keys: list[str]
    fact_ids: list[int] = Field(default_factory=list)
    values: dict = Field(default_factory=dict)
    limit: Any = None
    doc_types: list[str] = Field(default_factory=list)
    chainage_km: float | None = None


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _eq(a, b) -> bool:
    if _num(a) and _num(b):
        return abs(a - b) < 1e-9
    return str(a).strip().lower() == str(b).strip().lower()


def _rows(st: Store, table: str) -> list[dict]:
    return st.query(f'SELECT * FROM "{table}" ORDER BY doc_type, record_key')


def _cond_ok(row: dict, conds: list, settings: dict) -> bool:
    for c in conds or []:
        c = Condition.model_validate(c)
        left = settings.get(c.field[8:]) if c.field.startswith("setting.") else row.get(c.field)
        if left is None:
            return False
        try:
            if not _OPS[c.op](left, c.value):
                return False
        except TypeError:
            return False
    return True


def _field_fact_ids(st: Store, row: dict, fields: list[str]) -> list[int]:
    ids = json.loads(row.get("fact_ids_json") or "[]")
    if not ids:
        return []
    # flat columns are named after fields except a few (type <- structure_type, status <- remarks)
    alias = {"type": "structure_type", "status": "remarks"}
    want = {alias.get(f, f) for f in fields}
    q = ",".join("?" * len(ids))
    return [r["id"] for r in st.query(f"SELECT id, field FROM facts WHERE id IN ({q})", tuple(ids))
            if r["field"] in want]


def _chainage(row: dict) -> float | None:
    for c in CHAINAGE_COLS:
        if _num(row.get(c)):
            return row[c]
    return None


def _clean(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.endswith("_json")}


# ---------------- threshold ----------------
def check_threshold(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    field, op, tol, scale = p["field"], p["op"], float(p.get("tolerance", 0) or 0), float(p.get("scale", 1) or 1)
    lb = p.get("limit_by")
    hits = []
    for row in _rows(st, p["table"]):
        v = row.get(field)
        if not _num(v) or not _cond_ok(row, p.get("conditions"), settings):
            continue
        v = v * scale
        if p.get("abs"):
            v = abs(v)
        if lb:
            key = row.get(lb["field"])
            key = str(int(key)) if _num(key) and float(key).is_integer() else str(key)
            limit = (lb.get("map") or {}).get(key)
            if limit is None:
                continue
        else:
            limit = p["limit"]
        breach = {">=": v < limit - tol, ">": v <= limit - tol, "<=": v > limit + tol, "<": v >= limit + tol}[op]
        if breach:
            used = [field] + [c["field"] for c in p.get("conditions") or [] if not c["field"].startswith("setting.")]
            if lb:
                used.append(lb["field"])
            hits.append(Hit(record_keys=[row["record_key"]], fact_ids=_field_fact_ids(st, row, used),
                            values={**_clean(row), "value": round(v, 4), "field": field}, limit=limit,
                            doc_types=[row["doc_type"]], chainage_km=_chainage(row)))
    return hits


# ---------------- invalid values ----------------
def _where(st: Store, fact_id: int) -> str:
    s = st.sources(fact_id)
    if not s:
        return ""
    s = s[0]
    return f"{s['file_name']} {s['sheet']}!{s['cell']}" if s["sheet"] else f"{s['file_name']} p.{s['page']}"


def check_invalid_value(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    p = rule.params
    pats = {x.strip().lower() for x in p.get("patterns") or []}
    excl = {x.strip().lower() for x in p.get("exclude_patterns") or []}
    docs = p.get("doc_types") or []
    hits = []
    for f in st.facts():
        if docs and f["doc_type"] not in docs:
            continue
        raw = (f["value_raw"] or "").strip().lower()
        hit = raw in pats or (p.get("include_unparseable") and f["reason"] == "unparseable" and raw not in excl)
        if hit:
            hits.append(Hit(record_keys=[f["record_key"]], fact_ids=[f["id"]],
                            values={"field": f["field"], "value_raw": f["value_raw"], "where": _where(st, f["id"]),
                                    "record_type": f["record_type"]},
                            doc_types=[f["doc_type"]]))
    return hits


# ---------------- required documents ----------------
def check_required_document(rule: Rule, st: Store, settings: dict) -> list[Hit]:
    have = {r["doc_type"] for r in st.query("SELECT DISTINCT doc_type FROM files")}
    return [Hit(record_keys=[f"package:{d}"], values={"doc_type": d}) for d in rule.params["doc_types"]
            if d not in have]


CHECKS: dict[CheckType, Callable[[Rule, Store, dict], list[Hit]]] = {
    CheckType.threshold: check_threshold,
    CheckType.invalid_value: check_invalid_value,
    CheckType.required_document: check_required_document,
}
