"""Accuracy measurement (deliverable #4).

make_template: a spreadsheet listing which values a person should read from the source and write down.
It says WHERE to look (record, field, page/cell) but never shows our extracted value, so the labeller
isn't nudged. They may add rows for items on those pages that we missed (that's how recall is measured).
score: compares the filled sheet with the database."""
from __future__ import annotations

import json
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from ..normalize import parse_chainage, parse_quantity
from ..store import Store
from ..verify import CHAINAGE_FIELDS

COLUMNS = ["set", "file", "page_or_cell", "record_key_hint", "field", "correct_value", "labeller", "note"]
SETS = [
    ("1 Schedule B structures",
     "SELECT * FROM facts WHERE doc_type='schedule_b' AND record_type='structure' AND superseded_by IS NULL "
     "AND (record_key LIKE '%:VUP@%' OR record_key LIKE '%:LVUP@%' OR record_key LIKE '%:SVUP@%' OR "
     "record_key LIKE '%:PUP@%' OR record_key LIKE '%:MJB@%' OR record_key LIKE '%:MNB@%') "
     "AND field IN ('structure_type','ch_km','span_arrangement','clearance_m','lhs_width_m','rhs_width_m')"),
    ("2 TCS schedule PDF",
     "SELECT * FROM facts WHERE doc_type='tcs_schedule' AND field IN ('from_km','to_km','length_m','tcs_code') "
     "AND superseded_by IS NULL AND CAST(substr(record_key, instr(record_key,'#')+1) AS INTEGER) <= 30"),
    ("3 Plan & Profile curves",
     "SELECT f.* FROM facts f JOIN sources s ON s.fact_id=f.id WHERE f.doc_type='plan_profile' AND s.page BETWEEN 2 "
     "AND 11 AND f.field IN ('hip_km','radius_m','design_speed_kmph','e_pct') AND f.superseded_by IS NULL"),
    ("4 Cost estimate",
     "SELECT f.* FROM facts f JOIN sources s ON s.fact_id=f.id WHERE f.doc_type='cost_estimate' AND f.superseded_by "
     "IS NULL AND ((s.sheet='Abs-MCW(Wid)' AND f.field IN ('qty','unit','rate','amount') AND "
     "CAST(substr(f.record_key, instr(f.record_key,'#')+1) AS INTEGER) BETWEEN 1 AND 30) OR "
     "(s.sheet LIKE 'RECAP (HAM)%' AND f.field='amount_inr'))"),
]
ABSENT = "absent"
HELP = ("Fill 'correct_value' by reading the source yourself (open the file at page/cell). Copy exactly what is "
        "printed; do not correct it. If the value is NOT in the source, write ABSENT. Leave a cell blank only if you "
        "have not labelled that row yet (blank rows are ignored). If the pages contain an item that is not listed, "
        "add a row for it (set, file, page_or_cell, field, correct_value).")


def make_template(out: Path, db: Path) -> Path:
    st = Store(db)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "gold"
    ws.append(COLUMNS)
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDE3EC")
    for name, sql in SETS:
        for f in sorted(st.query(sql), key=lambda r: (r["record_key"], r["field"])):
            s = st.sources(f["id"])[0]
            where = f"{s['sheet']}!{s['cell']}" if s["sheet"] else f"p{s['page']}"
            ws.append([name, s["file_name"], where, f["record_key"], f["field"], None, None, None])
    for col, w in zip("ABCDEFGH", (24, 40, 18, 34, 18, 18, 12, 30)):
        ws.column_dimensions[col].width = w
    info = wb.create_sheet("how to fill")
    info["A1"] = HELP
    info["A1"].alignment = Alignment(wrap_text=True)
    info.column_dimensions["A"].width = 100
    out.mkdir(parents=True, exist_ok=True)
    path = out / "gold_template.xlsx"
    wb.save(path)
    return path


def _same(field: str, gold, fact: dict) -> bool:
    g = str(gold).strip()
    if field in CHAINAGE_FIELDS:
        a, b = parse_chainage(g), fact["value_norm"]
        return a is not None and b is not None and abs(a - float(b)) < 0.0005
    gn, _ = parse_quantity(g)
    fn = fact["value_norm"]
    if gn is not None and isinstance(fn, (int, float)) and not isinstance(fn, bool):
        return abs(gn - fn) <= 1e-6 * max(1.0, abs(gn))
    norm = lambda s: " ".join(str(s).lower().split()).replace(" x ", "x")
    return norm(g) in (norm(fact["value_raw"]), norm(fn))


def score(gold: Path, db: Path, out: Path) -> dict:
    st = Store(db)
    ws = openpyxl.load_workbook(gold, data_only=True).active
    rows = [dict(zip(COLUMNS, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    rows = [r for r in rows if r.get("correct_value") not in (None, "")]
    stats: dict[str, dict] = {}
    wrong_list = []
    for r in rows:
        for bucket in ("overall", str(r["set"]), f"{r['set']} / {r['field']}"):
            stats.setdefault(bucket, {"labelled": 0, "correct": 0, "wrong": 0, "missed": 0,
                                      "wrong_caught_by_verify": 0})
        facts = st.query("SELECT * FROM facts WHERE record_key=? AND field=? AND superseded_by IS NULL",
                         (r.get("record_key_hint") or "", r["field"]))
        fact = Store._fact_row(facts[0]) if facts else None
        is_absent = str(r["correct_value"]).strip().lower() == ABSENT
        if is_absent:
            outcome = "correct" if fact is None else "wrong"  # we must NOT have extracted anything
            if fact is not None:
                wrong_list.append({"key": r.get("record_key_hint"), "field": r["field"], "gold": "ABSENT",
                                   "extracted": fact["value_raw"], "verification": fact["verification"]})
        elif fact is None:
            outcome = "missed"
        elif _same(r["field"], r["correct_value"], fact):
            outcome = "correct"
        else:
            outcome = "wrong"
            wrong_list.append({"key": r.get("record_key_hint"), "field": r["field"], "gold": r["correct_value"],
                               "extracted": fact["value_raw"], "verification": fact["verification"]})
        for bucket in ("overall", str(r["set"]), f"{r['set']} / {r['field']}"):
            s = stats[bucket]
            s["labelled"] += 1
            s[outcome] += 1
            if outcome == "wrong" and fact["verification"] != "verified":
                s["wrong_caught_by_verify"] += 1
    for s in stats.values():
        s["precision"] = s["correct"] / (s["correct"] + s["wrong"]) if (s["correct"] + s["wrong"]) else None
        s["recall"] = s["correct"] / s["labelled"] if s["labelled"] else None
    out.mkdir(parents=True, exist_ok=True)
    md = ["# Extraction accuracy", "", "| Set / field | Labelled | Correct | Wrong | Missed | Wrong but flagged | "
          "Precision | Recall |", "|---|---|---|---|---|---|---|---|"]
    fmt = lambda v: "—" if v is None else f"{v:.1%}"
    for k, s in sorted(stats.items(), key=lambda kv: (kv[0] != "overall", kv[0])):
        md.append(f"| {k} | {s['labelled']} | {s['correct']} | {s['wrong']} | {s['missed']} | "
                  f"{s['wrong_caught_by_verify']} | {fmt(s['precision'])} | {fmt(s['recall'])} |")
    if wrong_list:
        md += ["", "## Wrong values", "", "```", json.dumps(wrong_list, indent=1), "```"]
    (out / "accuracy.md").write_text("\n".join(md) + "\n")
    return stats
