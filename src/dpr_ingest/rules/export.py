"""Exports: the observation letter (.docx; only officer-accepted/edited findings) and the findings register (.xlsx)."""
from __future__ import annotations

import io
from datetime import date

import docx
import openpyxl
from docx.shared import Pt
from openpyxl.styles import Alignment, Font, PatternFill

from ..store import Store
from .appdb import AppDB
from .engine import PREFIX, findings, fmt_ch, outcomes
from .model import SEVERITIES

LETTER_STATUSES = ("accepted", "edited")


def references(st: Store, fact_ids: list[int], limit: int = 6) -> list[str]:
    out = []
    for fid in fact_ids:
        for s in st.sources(fid):
            ref = (f"{s['file_name']}, sheet {s['sheet']}!{s['cell']}" if s["sheet"]
                   else f"{s['file_name']}, p.{s['page']}")
            if ref not in out:
                out.append(ref)
    return out[:limit] + ([f"and {len(out) - limit} more"] if len(out) > limit else [])


def _text(f: dict) -> tuple[str, str, str]:
    title = f.get("edited_title") or f["title"]
    msg = f.get("edited_message") or f["message"]
    msg = msg[len(PREFIX):] if msg.startswith(PREFIX) else msg
    return title, msg, f.get("edited_severity") or f["severity"]


def letter_docx(app: AppDB, project_id: int, officer: str) -> bytes:
    proj = app.project(project_id)
    st = Store(proj["package_db"])
    chosen = [f for f in findings(app, project_id=project_id) if f["status"] in LETTER_STATUSES]
    d = docx.Document()
    d.styles["Normal"].font.size = Pt(10.5)
    d.add_heading(f"Observations on DPR: {proj['name']}", level=1)
    d.add_paragraph(f"Date: {date.today().strftime('%d %b %Y')}    Reviewed by: {officer}")
    d.add_paragraph("This is a machine-assisted review. Each observation below was produced by an automated, "
                    "rule-based check of the DPR documents and was reviewed and accepted by the officer named above. "
                    "References point to the exact page or spreadsheet cell of the source document.")
    n = 0
    for sev in SEVERITIES:
        group = [f for f in chosen if _text(f)[2] == sev]
        if not group:
            continue
        d.add_heading(f"{sev} ({len(group)})", level=2)
        for f in group:
            n += 1
            title, msg, _ = _text(f)
            p = d.add_paragraph()
            p.add_run(f"Obs. {n}: {title}").bold = True
            if f["chainage_km"] is not None:
                p.add_run(f"  (Ch. {fmt_ch(f['chainage_km'])})")
            d.add_paragraph(msg)
            d.add_paragraph("Reference: " + "; ".join(references(st, f["fact_ids"])) if f["fact_ids"]
                            else "Reference: package contents")
            d.add_paragraph(f"Requirement: {f['clause']}")
            d.add_paragraph(f"Suggested action: {f['suggested_fix']}")
            if f.get("note"):
                d.add_paragraph(f"Officer's note: {f['note']}")
    if n == 0:
        d.add_paragraph("No observations have been accepted yet.")
    outs = outcomes(app, project_id=project_id)
    if outs:
        by = {c: [o for o in outs if o["confidence"] == c] for c in ("green", "orange", "red")}
        d.add_heading("Scope of the checks", level=2)
        d.add_paragraph(f"{len(outs)} checks were run: {len(by['green'])} checked fully, {len(by['orange'])} checked "
                        f"partly and {len(by['red'])} could not be done by the tool. The full list with reasons is in "
                        "the findings register (sheet 'Checks performed').")
        if by["red"]:
            d.add_paragraph("Not checked by the tool (to be checked by hand):")
            rules = {r.rule_id: r for r in app.current_rules()}
            for o in by["red"]:
                t = rules[o["rule_id"]].title if o["rule_id"] in rules else o["rule_id"]
                d.add_paragraph(f"{t} ({o['rule_id']}): {o['reason']}", style="List Bullet")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v):
    """Text from DPR files and officer notes must never become a spreadsheet formula."""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def register_xlsx(app: AppDB, project_id: int) -> bytes:
    st = Store(app.project(project_id)["package_db"])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Findings"
    head = ["#", "Severity", "Rule", "Title", "Chainage", "Message", "References", "Requirement", "Suggested action",
            "Status", "Officer", "Officer note", "Rule version"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE3EC")
    for i, f in enumerate(findings(app, project_id=project_id), start=1):
        title, msg, sev = _text(f)
        ws.append([safe_cell(v) for v in (
            i, sev, f["rule_id"], title, fmt_ch(f["chainage_km"]), msg, "; ".join(references(st, f["fact_ids"])),
            f["clause"], f["suggested_fix"], f["status"], f.get("officer") or "", f.get("note") or "",
            f["rule_version"])])
    for col, w in zip("ABCDEFGHIJKLM", (5, 10, 15, 40, 11, 70, 50, 40, 40, 10, 16, 30, 8)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    _checks_sheet(app, wb, project_id)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _checks_sheet(app: AppDB, wb, project_id: int) -> None:
    """What each rule checked: so the register says what was NOT checked as clearly as what was found."""
    ws = wb.create_sheet("Checks performed")
    ws.append(["Rule", "Title", "Category", "Confidence", "Result", "Checked", "Not checked", "Findings", "Reason",
               "Rule version"])
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE3EC")
    rules = {r.rule_id: r for r in app.current_rules()}
    fills = {"green": "D8EEDC", "orange": "FBE3C4", "red": "F6D0CC"}
    for o in outcomes(app, project_id=project_id):
        r = rules.get(o["rule_id"])
        ws.append([safe_cell(v) for v in (
            o["rule_id"], r.title if r else "", r.category if r else "", o["confidence"], o["status"].replace("_", " "),
            o["checked"], o["skipped"], o["findings"], o["reason"], o["rule_version"])])
        ws.cell(ws.max_row, 4).fill = PatternFill("solid", fgColor=fills.get(o["confidence"], "FFFFFF"))
    for col, w in zip("ABCDEFGHIJ", (18, 40, 16, 11, 16, 9, 11, 9, 90, 8)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
