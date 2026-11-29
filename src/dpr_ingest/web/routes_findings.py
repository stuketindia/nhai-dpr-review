"""Findings inbox: filtered list on the left, the selected finding with side-by-side evidence on the right."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import openpyxl
from fastapi import Form, Request
from fastapi.responses import HTMLResponse
from openpyxl.utils import column_index_from_string, get_column_letter

from ..rules.engine import PREFIX, findings
from ..rules.model import CATEGORIES, SEVERITIES
from ..rules.review import decide, history
from ..store import Store

FILTERS = ("severity", "category", "rule_id", "confidence", "status", "doc", "q", "ch")
MAX_EVIDENCE = 6


@lru_cache(maxsize=4)
def _wb(path: str):
    return openpyxl.load_workbook(path, data_only=True)


def excel_window(path: str, sheet: str, cell: str, rows: int = 4, cols: int = 3) -> dict:
    wb = _wb(path)
    names = {n.strip().lower(): n for n in wb.sheetnames}
    ws = wb[names[sheet.strip().lower()]]
    col = column_index_from_string("".join(ch for ch in cell if ch.isalpha()))
    row = int("".join(ch for ch in cell if ch.isdigit()))
    c0, r0 = max(1, col - cols), max(1, row - rows)
    grid = []
    for r in range(r0, row + rows + 1):
        grid.append({"n": r, "cells": [{"v": "" if ws.cell(r, c).value is None else str(ws.cell(r, c).value)[:40],
                                        "hl": (r, c) == (row, col)} for c in range(c0, col + cols + 1)]})
    return {"letters": [get_column_letter(c) for c in range(c0, col + cols + 1)], "rows": grid}


def evidence(st: Store, fact_ids: list[int]) -> list[dict]:
    paths = {r["file_id"]: r["path"] for r in st.query("SELECT file_id, path FROM files")}
    out = []
    for fid in fact_ids[:MAX_EVIDENCE]:
        f = st.fact(fid)
        if not f:
            continue
        for s in st.sources(fid)[:1]:
            item = {"fact_id": fid, "field": f["field"], "value": f["value_raw"], "file": s["file_name"],
                    "verification": f["verification"], "page": s["page"], "sheet": s["sheet"], "cell": s["cell"],
                    "source_id": s["id"], "section": s["section"]}
            if s["sheet"] and s["cell"] and s["file_id"] in paths:
                try:
                    item["xl"] = excel_window(paths[s["file_id"]], s["sheet"], s["cell"])
                except (KeyError, ValueError, FileNotFoundError):
                    item["xl"] = None
            out.append(item)
    return out


def _apply(fs: list[dict], p: dict) -> list[dict]:
    out = fs
    if p.get("doc"):
        out = [f for f in out if p["doc"] in f["doc_types"]]
    if p.get("q"):
        q = p["q"].lower()
        out = [f for f in out if q in (f["title"] + " " + f["message"] + " " + f["rule_id"]).lower()]
    if p.get("ch"):
        try:
            km = float(p["ch"])
            out = [f for f in out if f["chainage_km"] is not None and abs(f["chainage_km"] - km) <= 0.5]
        except ValueError:
            pass
    return out


def register(web, ctx) -> None:
    from .app import qs, templates

    def detail_ctx(request: Request, f: dict, error: str = "") -> dict:
        p = ctx.project()
        st = Store(p["package_db"])
        msg = f.get("edited_message") or f["message"]
        return {"f": f, "ev": evidence(st, f["fact_ids"]), "more": max(0, len(f["fact_ids"]) - MAX_EVIDENCE),
                "body": msg[len(PREFIX):] if msg.startswith(PREFIX) else msg, "machine": msg.startswith(PREFIX),
                "history": history(ctx.app, p["project_id"], f["fingerprint"])[:5], "error": error,
                "officer": ctx.officer(request), "severities": SEVERITIES}

    def get_finding(fid: int) -> dict | None:
        p = ctx.project()
        return next((f for f in findings(ctx.app, project_id=p["project_id"]) if f["id"] == fid), None) if p else None

    @web.get("/findings", response_class=HTMLResponse)
    def inbox(request: Request, id: int | None = None):
        p = ctx.project()
        if not p:
            return ctx.page(request, "findings.html", "findings", "Findings", items=[], sel=None, params={})
        params = {k: request.query_params.get(k, "") for k in FILTERS}
        eq = {k: params[k] for k in ("severity", "category", "rule_id", "confidence", "status") if params[k]}
        allf = findings(ctx.app, project_id=p["project_id"])
        items = _apply(findings(ctx.app, project_id=p["project_id"], **eq), params)
        sel = next((f for f in items if f["id"] == id), None) or next((f for f in allf if f["id"] == id), None) \
            or (items[0] if items else None)
        rules = sorted({f["rule_id"] for f in allf})
        docs = sorted({d for f in allf for d in f["doc_types"]})
        extra = detail_ctx(request, sel) if sel else {}
        return ctx.page(request, "findings.html", "findings", "Findings", items=items, sel=sel, params=params,
                        rules=rules, docs=docs, categories=CATEGORIES, total=len(allf),
                        link=lambda f: "/findings?" + qs(**{**params, "id": f["id"]}), **{k: v for k, v in extra.items() if k not in ("officer", "severities")})

    @web.get("/findings/{fid}/detail", response_class=HTMLResponse)
    def detail(request: Request, fid: int):
        f = get_finding(fid)
        if not f:
            return HTMLResponse("Finding not found in the latest run.", status_code=404)
        return templates.TemplateResponse(request, "_finding_detail.html", detail_ctx(request, f))

    @web.post("/findings/{fid}/decide", response_class=HTMLResponse)
    def decide_route(request: Request, fid: int, status: str = Form(...), note: str = Form(""),
                     edited_title: str = Form(""), edited_message: str = Form(""), edited_severity: str = Form("")):
        f = get_finding(fid)
        if not f:
            return HTMLResponse("Finding not found in the latest run.", status_code=404)
        try:
            decide(ctx.app, ctx.project()["project_id"], f["fingerprint"], status, officer=ctx.officer(request),
                   evidence_hash=f["evidence_hash"], note=note, edited_title=edited_title or None,
                   edited_message=edited_message or None,
                   edited_severity=edited_severity if edited_severity in SEVERITIES else None)
        except ValueError as exc:
            return templates.TemplateResponse(request, "_finding_detail.html", detail_ctx(request, f, str(exc)),
                                              status_code=400)
        return templates.TemplateResponse(request, "_finding_detail.html", detail_ctx(request, get_finding(fid)))
