"""SQLite store: facts + sources (the audit trail), links, chunks, and flat rule-ready tables."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import Chunk, Fact
from .normalize import is_numeric_field

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(
  file_id TEXT PRIMARY KEY, path TEXT, name TEXT, doc_type TEXT, sha256 TEXT,
  pages INTEGER, text_pages INTEGER, notes TEXT);
CREATE TABLE IF NOT EXISTS facts(
  id INTEGER PRIMARY KEY, record_type TEXT, record_key TEXT, field TEXT, value_raw TEXT,
  value_norm_json TEXT, unit TEXT, method TEXT, verification TEXT, reason TEXT, confidence REAL,
  chainage_system TEXT, inputs_json TEXT, extractor_ver TEXT, doc_type TEXT,
  superseded_by INTEGER NULL);
CREATE INDEX IF NOT EXISTS facts_key ON facts(record_type, record_key, field);
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY, fact_id INTEGER REFERENCES facts(id), file_id TEXT, file_name TEXT,
  doc_type TEXT, page INTEGER, x0 REAL, y0 REAL, x1 REAL, y1 REAL, sheet TEXT, cell TEXT, slide INTEGER,
  section TEXT, table_id TEXT, row INTEGER, col INTEGER, text_snippet TEXT);
CREATE INDEX IF NOT EXISTS sources_fact ON sources(fact_id);
CREATE TABLE IF NOT EXISTS links(
  id INTEGER PRIMARY KEY, record_type TEXT, key_a TEXT, key_b TEXT, score REAL, delta_km REAL,
  method TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS chunks(
  id INTEGER PRIMARY KEY, file_id TEXT, page INTEGER, x0 REAL, y0 REAL, x1 REAL, y1 REAL,
  section TEXT, text TEXT, chainages_json TEXT, method TEXT, verification TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, content='chunks', content_rowid='id');
CREATE TABLE IF NOT EXISTS rejections(
  id INTEGER PRIMARY KEY, file_id TEXT, field TEXT, value_raw TEXT, reason TEXT, payload_json TEXT);
CREATE TABLE IF NOT EXISTS run_log(id INTEGER PRIMARY KEY, step TEXT, status TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS alias_suggestions(
  id INTEGER PRIMARY KEY, key TEXT, label TEXT, record_type TEXT, file_id TEXT, file_name TEXT, doc_type TEXT,
  status TEXT, facts_found INTEGER, reason TEXT);
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY, fact_id INTEGER NULL, rejection_id INTEGER NULL, file_id TEXT,
  field TEXT, value_raw TEXT, reason TEXT, status TEXT, resolution_fact_id INTEGER NULL);
CREATE TABLE IF NOT EXISTS ticket_attempts(
  id INTEGER PRIMARY KEY, ticket_id INTEGER, n INTEGER, tool TEXT, args_json TEXT,
  candidates_json TEXT, note TEXT);
"""

# flat table -> (record_type, {column: field})
FLAT_TABLES: dict[str, tuple[str, dict[str, str]]] = {
    "report_items": ("report_item", {"kind": "kind", "name": "name", "found": "found"}),
    "project_limits": ("project_limits", {"start_km": "start_km", "end_km": "end_km"}),
    "existing_row_lengths": ("existing_row_length", {"bands_km": "bands_km", "existing_km": "existing_km",
                                                     "difference_km": "difference_km"}),
    "drawing_sheets": ("drawing_sheet", {"page": "page", "name": "name", "paper": "paper",
                                         "paper_size": "paper_size", "width_pt": "width_pt", "height_pt": "height_pt",
                                         "scale_h": "scale_h", "scale_v": "scale_v", "plan_scale": "plan_scale",
                                         "from_km": "from_km", "to_km": "to_km", "span_km": "span_km"}),
    "structures": ("structure", {
        "type": "structure_type", "ch_km": "ch_km", "chainage_system": "_chainage_system",
        "span_arrangement": "span_arrangement", "span_count": "span_count", "total_span_m": "total_span_m",
        "min_span_m": "min_span_m",
        "clearance_m": "clearance_m", "lhs_width_m": "lhs_width_m", "rhs_width_m": "rhs_width_m",
        "skew_deg": "skew_deg", "status": "remarks"}),
    "tcs_segments": ("tcs_segment", {
        "from_km": "from_km", "to_km": "to_km", "length_m": "length_m", "tcs_code": "tcs_code",
        "description": "description", "lane_config": "lane_config", "terrain": "terrain"}),
    "h_curves": ("h_curve", {
        "hip_km": "hip_km", "start_km": "start_km", "end_km": "end_km", "radius_m": "radius_m",
        "min_radius_m": "min_radius_m", "ls_in_m": "ls_in_m", "ls_out_m": "ls_out_m",
        "design_speed_kmph": "design_speed_kmph", "e_pct": "e_pct"}),
    "v_curves": ("v_curve", {
        "pvi_km": "pvi_km", "type": "type", "length_m": "length_m", "k_value": "k_value",
        "design_speed_kmph": "design_speed_kmph", "min_k_stopping": "min_k_stopping",
        "min_k_headlight": "min_k_headlight", "grade_in": "grade_in", "grade_out": "grade_out"}),
    "listed_sections": ("listed_section", {
        "from_km": "from_km", "to_km": "to_km", "length_m": "length_m", "speed_kmph": "speed_kmph",
        "kind": "kind", "description": "description", "land_use": "land_use", "length_diff_m": "length_diff_m",
        "gap_to_next_m": "gap_to_next_m"}),
    "boq_items": ("boq_item", {
        "sheet": "_sheet", "item_no": "_item_no", "item_ref": "item_ref", "morth_ref": "morth_ref",
        "description": "description", "unit": "unit", "qty": "qty", "rate": "rate", "amount": "amount",
        "spec_ref_stated": "spec_ref_stated"}),
    "cost_summary": ("cost_summary", {"label": "label", "amount_inr": "amount_inr"}),
    "tcs_sections": ("tcs_section", {"tcs_code": "tcs_code", "carriageway_mm": "carriageway_mm",
                                     "paved_shoulder_mm": "paved_shoulder_mm",
                                     "earthen_shoulder_mm": "earthen_shoulder_mm"}),
    "widening_refs": ("widening_ref", {"band": "band", "adopted_m": "adopted_m"}),
    "deviations": ("deviation", {"sr": "sr", "clause": "clause", "item": "item", "description": "description"}),
    "table_totals": ("table_total", {"printed_total": "printed_total",
                                     "computed_sum": "computed_sum", "diff": "diff"}),
    "qty_traces": ("qty_trace", {
        "qty": "qty", "qty_formula": "qty_formula", "typed_in": "typed_in", "ref_sheet": "ref_sheet",
        "ref_cell": "ref_cell", "ref_value": "ref_value", "item_header_row": "item_header_row",
        "in_item_block": "in_item_block", "qty_diff": "qty_diff", "lines_sum": "lines_sum", "sum_diff": "sum_diff"}),
    "facilities": ("facility", {"kind": "kind", "ch_km": "ch_km", "side": "side", "nos": "nos"}),
    "msa_years": ("msa_year", {"year": "year", "location": "location", "total": "total", "cumulative": "cumulative",
                               "msa_diff": "msa_diff", "msa_excess": "msa_excess", "total_diff": "total_diff",
                               "cum_diff": "cum_diff"}),
    "msa_params": ("msa_param", {"ldf": "ldf", "dir_factor": "dir_factor", "opening_year": "opening_year",
                                 "growth_min_pct": "growth_min_pct"}),
    "pcu_years": ("pcu_year", {"year": "year", "total_pcu": "total_pcu", "sum_diff": "sum_diff"}),
    "code_citations": ("code_citation", {"code": "code", "edition": "edition"}),
    "junctions": ("junction", {"ch_km": "ch_km", "jtype": "jtype", "category": "category", "leads_to": "leads_to",
                                "type_stated": "type_stated"}),
    "junction_counts": ("junction_count", {"category": "category", "stated": "stated", "listed": "listed",
                                           "diff": "diff", "grade_separated_listed": "grade_separated_listed"}),
    "feature_counts": ("feature_count", {"kind": "kind", "name": "name", "count": "count"}),
    "cost_lines": ("cost_line", {"ref": "ref", "head": "head", "label": "label", "formula": "formula", "amount_cr": "amount_cr",
                                 "expected_cr": "expected_cr", "excess_cr": "excess_cr", "rate_pct": "rate_pct", "base": "base"}),
    "cost_comparisons": ("cost_comparison", {"head": "head", "name": "name", "role": "role", "amount_cr": "amount_cr"}),
    "cost_subestimates": ("cost_subestimate", {"head": "head", "name": "name", "amount_cr": "amount_cr"}),
    "normative_costs": ("normative_cost", {"lower_pct": "lower_pct", "upper_pct": "upper_pct", "adopted_pct": "adopted_pct", "outside_pct": "outside_pct"}),
    "escalation_statements": ("escalation_statement", {"label": "label", "rate_pct": "rate_pct", "amount_cr": "amount_cr"}),
    "escalation_summaries": ("escalation_summary", {"distinct_rates": "distinct_rates"}),
    "material_quantities": ("material_qty", {"material": "material", "qty": "qty", "unit": "unit"}),
    "economic_costs": ("economic_cost", {"basis": "basis", "amount_cr": "amount_cr"}),
    "land_areas": ("land_area", {"kind": "kind", "name": "name", "area_ha": "area_ha"}),
    "sign_counts": ("sign_count", {"kind": "kind", "name": "name", "count": "count", "unclassified": "unclassified"}),
    "project_lengths": ("project_length", {"kind": "kind", "name": "name", "length_km": "length_km"}),
    "toll_gaps": ("toll_gap", {"gap_km": "gap_km", "ref_km": "ref_km", "diff_km": "diff_km", "toll_a_km": "toll_a_km",
                               "toll_b_km": "toll_b_km", "primary": "primary"}),
    "clearances": ("clearance", {"kind": "kind", "name": "name", "required": "required", "length_km": "length_km"}),
    "ai_answers": ("ai_answer", {"answer": "answer", "reason": "reason", "n_passages": "n_passages",
                                 "pages_searched": "pages_searched", "quote_1": "quote_1", "quote_2": "quote_2",
                                 "quote_3": "quote_3"}),
    "traffic_stations": ("traffic_station", {"chainage_km": "chainage_km", "adt_stated": "adt_stated", "days": "days",
                                             "adt_mean": "adt_mean", "adt_diff": "adt_diff"}),
    "traffic_survey_summaries": ("traffic_survey_summary", {"tvc_stations": "tvc_stations", "tvc_days_min": "tvc_days_min",
                                                            "axle_stations": "axle_stations", "axle_days": "axle_days"}),
    "vdfs": ("vdf", {"kind": "kind", "vclass": "vclass", "name": "name", "location": "location", "vdf": "vdf"}),
    "base_traffic": ("base_traffic", {"section": "section", "veh_day": "veh_day", "pcu_day": "pcu_day"}),
    "projection_spans": ("projection_span", {"table": "table", "first_year": "first_year", "last_year": "last_year",
                                             "span_years": "span_years"}),
    "env_lengths": ("env_length", {"kind": "kind", "basis": "basis", "name": "name", "length_km": "length_km"}),
    "tcs_layers": ("tcs_layer", {"layer": "layer", "thickness_mm": "thickness_mm"}),
    "railway_crossings": ("railway_crossing", {"kind": "kind", "name": "name", "ch_km": "ch_km", "tvu": "tvu",
                                               "tvu_stated": "tvu_stated"}),
    "kmz_marker_summaries": ("kmz_marker_summary", {"markers": "markers", "first_km": "first_km", "last_km": "last_km",
                                                    "ground_km": "ground_km", "max_excess_m": "max_excess_m",
                                                    "worst_pair": "worst_pair"}),
    "land_totals": ("land_total", {"computed_ha": "computed_ha", "printed_ha": "printed_ha", "diff_ha": "diff_ha"}),
    "cost_list_items": ("cost_list_item", {"sheet": "sheet", "item": "item", "ch_km": "ch_km",
                                           "structure_type": "structure_type"}),
    "kmz_marker_pairs": ("kmz_marker_pair", {"from_km": "from_km", "to_km": "to_km", "ground_m": "ground_m",
                                             "excess_m": "excess_m"}),
    "layer_measures": ("layer_measure", {"sheet": "sheet", "line": "line", "layer": "layer", "road": "road",
                                         "design_param": "design_param", "depth_mm": "depth_mm"}),
    "design_params": ("design_param", {
        "param": "_field", "value": "_value", "unit": "_unit",
        "applies_from_km": "applies_from_km", "applies_to_km": "applies_to_km"}),
}

_RANK = {"verified": 0, "needs_check": 1, "failed": 2}


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # the viewer serves requests from worker threads; sqlite itself serialises access
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row

    def init_schema(self) -> None:
        self.db.executescript(SCHEMA)
        self.db.commit()

    # ---------- writes ----------
    def add_file(self, file_id, path, name, doc_type, sha256, pages, text_pages, notes="") -> None:
        self.db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?,?)",
                        (file_id, str(path), name, doc_type, sha256, pages, text_pages, notes))
        self.db.commit()

    def add_fact(self, f: Fact, commit: bool = True) -> int:
        cur = self.db.execute(
            "INSERT INTO facts(record_type,record_key,field,value_raw,value_norm_json,unit,method,verification,"
            "reason,confidence,chainage_system,inputs_json,extractor_ver,doc_type) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f.record_type, f.record_key, f.field, f.value_raw, json.dumps(f.value_norm), f.unit, f.method.value,
             f.verification.value, f.reason, f.confidence,
             f.chainage_system.value if f.chainage_system else None, json.dumps(f.inputs), f.extractor_ver,
             f.sources[0].doc_type.value))
        fid = cur.lastrowid
        for s in f.sources:
            b = s.bbox or (None, None, None, None)
            self.db.execute(
                "INSERT INTO sources(fact_id,file_id,file_name,doc_type,page,x0,y0,x1,y1,sheet,cell,slide,section,"
                "table_id,row,col,text_snippet) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (fid, s.file_id, s.file_name, s.doc_type.value, s.page, *b, s.sheet, s.cell, s.slide, s.section,
                 s.table_id, s.row, s.col, s.text_snippet))
        if commit:
            self.db.commit()
        return fid

    def add_facts(self, facts: list[Fact]) -> list[int]:
        ids = [self.add_fact(f, commit=False) for f in facts]
        self.db.commit()
        return ids

    def reject(self, file_id: str, field: str, value_raw: str, reason: str, payload: dict) -> int:
        cur = self.db.execute("INSERT INTO rejections(file_id,field,value_raw,reason,payload_json) VALUES(?,?,?,?,?)",
                              (file_id, field, value_raw, reason, json.dumps(payload, default=str)))
        self.db.commit()
        return cur.lastrowid

    def add_chunk(self, c: Chunk, commit: bool = True) -> int:
        b = c.bbox or (None, None, None, None)
        cur = self.db.execute(
            "INSERT INTO chunks(file_id,page,x0,y0,x1,y1,section,text,chainages_json,method,verification)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (c.file_id, c.page, *b, c.section, c.text, json.dumps(c.chainages), c.method.value, c.verification.value))
        self.db.execute("INSERT INTO chunks_fts(rowid, text) VALUES(?,?)", (cur.lastrowid, c.text))
        if commit:
            self.db.commit()
        return cur.lastrowid

    def add_link(self, record_type, key_a, key_b, score, delta_km, method, reason) -> None:
        self.db.execute("INSERT INTO links(record_type,key_a,key_b,score,delta_km,method,reason) VALUES(?,?,?,?,?,?,?)",
                        (record_type, key_a, key_b, score, delta_km, method, reason))

    def add_alias_suggestion(self, s: dict) -> None:
        self.db.execute("INSERT INTO alias_suggestions(key,label,record_type,file_id,file_name,doc_type,status,"
                        "facts_found,reason) VALUES(?,?,?,?,?,?,?,?,?)",
                        tuple(s.get(k) for k in ("key", "label", "record_type", "file_id", "file_name", "doc_type",
                                                 "status", "facts_found", "reason")))

    def log(self, step: str, status: str, detail: str = "") -> None:
        self.db.execute("INSERT INTO run_log(step,status,detail) VALUES(?,?,?)", (step, status, detail))
        self.db.commit()

    def commit(self) -> None:
        self.db.commit()

    # ---------- reads ----------
    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, params)]

    @staticmethod
    def _fact_row(r: dict) -> dict:
        r["value_norm"] = json.loads(r.pop("value_norm_json")) if r.get("value_norm_json") is not None else None
        r["inputs"] = json.loads(r.pop("inputs_json") or "[]")
        return r

    def facts(self, record_type: str | None = None, include_superseded: bool = False, **filters) -> list[dict]:
        where, params = [], []
        if record_type:
            where.append("record_type=?"); params.append(record_type)
        if not include_superseded:
            where.append("superseded_by IS NULL")
        for k, v in filters.items():
            where.append(f"{k}=?"); params.append(v)
        sql = "SELECT * FROM facts" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id"
        return [self._fact_row(r) for r in self.query(sql, tuple(params))]

    def fact(self, fact_id: int) -> dict | None:
        rows = self.query("SELECT * FROM facts WHERE id=?", (fact_id,))
        return self._fact_row(rows[0]) if rows else None

    def sources(self, fact_id: int) -> list[dict]:
        return self.query("SELECT * FROM sources WHERE fact_id=? ORDER BY id", (fact_id,))

    def search(self, q: str, limit: int = 20) -> list[dict]:
        return self.query("SELECT c.* FROM chunks_fts f JOIN chunks c ON c.id=f.rowid WHERE chunks_fts MATCH ? "
                          "ORDER BY rank LIMIT ?", (q, limit))

    # ---------- flat tables ----------
    def build_flat_tables(self) -> None:
        for table, (rtype, cols) in FLAT_TABLES.items():
            self.db.execute(f'DROP TABLE IF EXISTS "{table}"')
            colnames = ["doc_type", "record_key"] + list(cols) + ["min_verification", "fact_ids_json", "extra_json"]
            self.db.execute(f'CREATE TABLE "{table}"(' + ",".join(f'"{c}"' for c in colnames) + ")")
            facts = self.facts(rtype)
            if rtype == "design_param":
                rows = [self._design_param_row(f) for f in facts]
            else:
                groups: dict[str, list[dict]] = {}
                for f in facts:
                    groups.setdefault(f["record_key"], []).append(f)
                rows = [self._group_row(key, fs, cols) for key, fs in groups.items()]
            for row in rows:
                self.db.execute(f'INSERT INTO "{table}" VALUES(' + ",".join("?" * len(colnames)) + ")",
                                [row.get(c) for c in colnames])
        self.db.commit()

    @staticmethod
    def _val(f: dict):
        v = f["value_norm"]
        if isinstance(v, (list, dict)):
            return json.dumps(v)
        if v is None:  # a number we could not read stays NULL in a numeric column, never the raw text
            return None if is_numeric_field(f["field"]) else f["value_raw"]
        return v

    def _group_row(self, key: str, fs: list[dict], cols: dict[str, str]) -> dict:
        by_field: dict[str, dict] = {}
        for f in fs:
            by_field.setdefault(f["field"], f)
        row = {"doc_type": fs[0]["doc_type"], "record_key": key}
        used = set()
        for col, field in cols.items():
            if field == "_chainage_system":
                ch = by_field.get("ch_km")
                row[col] = ch["chainage_system"] if ch else None
            elif field == "_sheet":
                row[col] = key.split(":", 1)[-1].rsplit("#", 1)[0]
            elif field == "_item_no":
                row[col] = key.rsplit("#", 1)[-1]
            elif field in by_field:
                row[col] = self._val(by_field[field]); used.add(field)
        row["extra_json"] = json.dumps({k: self._val(f) for k, f in by_field.items() if k not in used})
        row["fact_ids_json"] = json.dumps([f["id"] for f in fs])
        row["min_verification"] = max((f["verification"] for f in fs), key=lambda v: _RANK.get(v, 9))
        return row

    def _design_param_row(self, f: dict) -> dict:
        return {"doc_type": f["doc_type"], "record_key": f["record_key"], "param": f["field"],
                "value": self._val(f), "unit": f["unit"], "min_verification": f["verification"],
                "fact_ids_json": json.dumps([f["id"]]), "extra_json": "{}"}
