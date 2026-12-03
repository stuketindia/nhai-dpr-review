"""Rules are data. A rule = one of 8 check types + parameters an officer can edit."""
from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Literal

import yaml
import math
import re
import string

from pydantic import BaseModel, Field, field_validator

from ..store import FLAT_TABLES

CATALOGUE = Path(__file__).parent / "catalogue.yaml"
SEVERITIES = ("Critical", "Major", "Minor", "Advisory")
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}
CATEGORIES = ("Geometry", "Structures", "Cross-document", "BOQ", "Completeness", "Data quality", "Facilities",
              "Pavement", "Traffic", "Road furniture", "Design standards", "Environment")
OPS = ("=", "!=", "<", "<=", ">", ">=", "in", "not in")
LINK_TYPES = ("structure", "tcs_segment", "h_curve", "design_param", "facility", "junction", "feature", "cost_line", "land",
              "length", "clearance", "project_limits", "vdf_survey", "vdf_used",
              "env_length", "cost_comparison", "economic_cost", "sign_count")


class CheckType(str, Enum):
    threshold = "threshold"
    match = "match"
    presence = "presence"
    formula = "formula"
    within_range = "within_range"
    invalid_value = "invalid_value"
    required_document = "required_document"
    required_item = "required_item"
    manual = "manual"  # not automated yet: always reported as "officer to check", never silently skipped
    ai = "ai"  # a question put to the AI with passages code chose; kept only with quotes found on the page
    in_set = "in_set"  # a value must equal one of another document's values (no reliable link between the two)


class Condition(BaseModel):
    field: str  # a column of the rule's table, or "setting.<key>" (project setting)
    op: Literal["=", "!=", "<", "<=", ">", ">=", "in", "not in"]
    value: Any


class Rule(BaseModel):
    rule_id: str = Field(pattern=r"^[A-Z][A-Z0-9-]+$")
    version: int = 1
    enabled: bool = True
    check_type: CheckType
    title: str
    category: Literal["Geometry", "Structures", "Cross-document", "BOQ", "Completeness", "Data quality", "Facilities",
                      "Pavement", "Traffic", "Road furniture", "Design standards", "Environment"]
    severity: Literal["Critical", "Major", "Minor", "Advisory"]
    params: dict = Field(default_factory=dict)
    clause: str
    clause_source: str = ""
    clause_page: str = ""
    suggested_fix: str
    message_template: str

    @field_validator("clause_source")
    @classmethod
    def _http_only(cls, v: str) -> str:
        v = (v or "").strip()
        if v and not re.match(r"^https?://", v, re.I):
            raise ValueError("source link must start with http:// or https://")
        return v

    @field_validator("message_template")
    @classmethod
    def _safe_template(cls, v: str) -> str:
        """Only plain {name} placeholders with a short format (e.g. {value:.1f}); no attribute/index access."""
        try:
            parts = list(string.Formatter().parse(v or ""))
        except ValueError as exc:
            raise ValueError(f"finding text: {exc}") from exc
        for _, name, spec, conv in parts:
            if name is None:
                continue
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise ValueError(f"finding text: placeholder {{{name}}} must be a plain field name")
            if conv or (spec and not re.fullmatch(r"[<>^]?\d{0,2}(\.\d{1,2})?[fdge%]?", spec)):
                raise ValueError(f"finding text: format '{spec}' for {{{name}}} is not allowed")
        return v

    # ---------------- validation of params against the real tables ----------------
    def validate_params(self, cols: dict[str, list[str]]) -> list[str]:
        p, errs = self.params, []

        def table(key="table") -> list[str] | None:
            t = p.get(key)
            if t not in cols:
                errs.append(f"{key}: unknown table {t!r}")
                return None
            return cols[t]

        def field(tcols, name, key="field"):
            if tcols is not None and name not in tcols:
                errs.append(f"{key}: unknown field {name!r}")

        def number(key, required=True):
            v = p.get(key)
            if v is None and not required:
                return
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                errs.append(f"{key}: must be a number, got {v!r}")
            elif not math.isfinite(v):
                errs.append(f"{key}: must be a finite number, got {v!r}")

        def conditions(tcols):
            for c in p.get("conditions", []) or []:
                try:
                    c = Condition.model_validate(c)
                except Exception as exc:  # noqa: BLE001
                    errs.append(f"conditions: {exc}")
                    continue
                if not c.field.startswith("setting."):
                    field(tcols, c.field, "conditions")

        ct = self.check_type
        if ct == CheckType.threshold:
            tc = table()
            field(tc, p.get("field"))
            if p.get("op") not in (">=", "<=", ">", "<", "="):
                errs.append(f"op: must be one of >= <= > < =, got {p.get('op')!r}")
            if "limit_by" in p:
                lb = p["limit_by"] or {}
                field(tc, lb.get("field"), "limit_by.field")
                for k, v in (lb.get("map") or {}).items():
                    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                        errs.append(f"limit_by.map[{k}]: must be a finite number, got {v!r}")
            elif "limit_from" in p:
                lf = p["limit_from"] or {}
                prm = lf.get("param")
                if isinstance(prm, list):
                    if not prm or not all(str(x).strip() for x in prm):
                        errs.append("limit_from.param: name the declared value(s) to compare with")
                    elif p.get("op") != "=":
                        errs.append("limit_from.param: a list of candidates only works with op =")
                elif not str(prm or "").strip():
                    errs.append("limit_from.param: name the declared value to compare with")
            else:
                number("limit")
            number("tolerance", required=False)
            number("scale", required=False)
            conditions(tc)
        elif ct == CheckType.match:
            if p.get("link_type") not in LINK_TYPES:
                errs.append(f"link_type: must be one of {LINK_TYPES}")
            tname = {"structure": "structures", "tcs_segment": "tcs_segments", "h_curve": "h_curves",
                     "design_param": "design_params", "facility": "facilities",
                     "junction": "junctions", "feature": "feature_counts", "cost_line": "cost_lines",
                     "land": "land_areas", "length": "project_lengths", "clearance": "clearances",
                     "project_limits": "project_limits", "vdf_survey": "vdfs", "vdf_used": "vdfs", "env_length": "env_lengths", "cost_comparison": "cost_comparisons",
                     "economic_cost": "economic_costs", "sign_count": "sign_counts"}.get(
                p.get("link_type"))
            for f in p.get("fields", []) or []:
                field(cols.get(tname), f, "fields")
            if not p.get("fields"):
                errs.append("fields: at least one field to compare")
            number("tolerance", required=False)
        elif ct == CheckType.presence:
            tc = table()
            conditions(tc)
            if p.get("link_type") not in LINK_TYPES:
                errs.append(f"link_type: must be one of {LINK_TYPES}")
            if not p.get("target_doc"):
                errs.append("target_doc: required")
        elif ct == CheckType.formula:
            tc = table()
            if p.get("kind") == "row_product":
                for k in ("a", "b", "c"):
                    field(tc, p.get(k), k)
            elif p.get("kind") == "group_sum":
                field(tc, p.get("c"), "c")
                if not p.get("total_key_suffix"):
                    errs.append("total_key_suffix: required for group_sum")
            else:
                errs.append("kind: must be row_product or group_sum")
            number("tolerance", required=False)
        elif ct == CheckType.within_range:
            tc = table()
            conditions(tc)
            for f in p.get("chainage_fields", []) or []:
                field(tc, f, "chainage_fields")
            if not p.get("chainage_fields"):
                errs.append("chainage_fields: at least one")
            if not p.get("range_kinds") and p.get("range_table") != "project_limits":
                errs.append("range_kinds: at least one (or range_table: project_limits)")
            for c in p.get("range_conditions", []) or []:
                field(cols.get("listed_sections"), c.get("field"), "range_conditions")
            if p.get("match_field"):
                field(tc, p["match_field"].get("row"), "match_field.row")
                field(cols.get("listed_sections"), p["match_field"].get("range"), "match_field.range")
            number("tolerance_km", required=False)
        elif ct == CheckType.invalid_value:
            if not p.get("patterns") and not p.get("include_unparseable"):
                errs.append("patterns or include_unparseable: give at least one")
        elif ct == CheckType.required_document:
            if not p.get("doc_types"):
                errs.append("doc_types: at least one")
        elif ct == CheckType.required_item:
            from ..models import DocType
            from ..parsers.completeness import vocabulary
            if p.get("doc") not in {d.value for d in DocType} | {"package"}:
                errs.append("doc: choose a known document type or package")
            if p.get("docs") is not None and (not isinstance(p["docs"], list) or not p["docs"]
                    or any(d not in {x.value for x in DocType} for d in p["docs"])):
                errs.append("docs: name the document types to check independently")
            kinds = p.get("kinds")
            if not isinstance(kinds, list) or not kinds or any(not isinstance(k, str) or k not in vocabulary() for k in kinds):
                errs.append("kinds: list at least one known item kind")
            if isinstance(p.get("min_count", 1), bool) or not isinstance(p.get("min_count", 1), int) or p.get("min_count", 1) < 1:
                errs.append("min_count: must be a positive integer")

        elif ct == CheckType.in_set:
            for t, fld in ((p.get("table"), p.get("field")), (p.get("ref_table"), p.get("ref_field"))):
                if t not in cols:
                    errs.append(f"table: unknown table {t!r}")
                else:
                    field(cols.get(t), fld, "field")
            for k in ("doc", "ref_doc"):
                if not p.get(k):
                    errs.append(f"{k}: the document whose values are compared")
            number("tolerance", required=False)
        elif ct == CheckType.ai:
            from ..models import DocType
            known = {d.value for d in DocType}
            if not str(p.get("question") or "").strip():
                errs.append("question: say what the AI is asked")
            if not p.get("docs"):
                errs.append("docs: at least one document type to search")
            for d in p.get("docs") or []:
                if d not in known:
                    errs.append(f"docs: unknown document type {d!r}")
            kws = p.get("keywords")
            if not isinstance(kws, list) or len([k for k in kws if str(k).strip()]) < 2:
                errs.append("keywords: at least two words that find the passages to read")
        elif ct == CheckType.manual:
            if not str(p.get("what") or "").strip():
                errs.append("what: say what the officer has to check")
            from ..models import DocType
            known = {d.value for d in DocType}
            if not p.get("docs"):
                errs.append("docs: at least one document type")
            for d in p.get("docs") or []:
                if d not in known:
                    errs.append(f"docs: unknown document type {d!r}")
        return errs


def flat_columns() -> dict[str, list[str]]:
    return {t: ["doc_type", "record_key", *cols] for t, (_, cols) in FLAT_TABLES.items()}


def load_catalogue(path: Path = CATALOGUE) -> list[Rule]:
    return [Rule.model_validate(r) for r in yaml.safe_load(Path(path).read_text())]
