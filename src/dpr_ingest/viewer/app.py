"""Click-to-source viewer: browse the rule-ready tables, click any value, see it highlighted in its source."""
from __future__ import annotations

import json
from functools import lru_cache
from html import escape as e
from pathlib import Path

import openpyxl
import pymupdf
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from openpyxl.utils import column_index_from_string, get_column_letter

from ..store import FLAT_TABLES, Store

CSS = """
:root{--ink:#1d2433;--muted:#5d6678;--line:#e3e6ec;--bg:#f7f8fa;--ok:#1f7a4d;--warn:#a15c00;--bad:#b42318;--hl:#ffe066}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:var(--bg)}
header{background:#14213d;color:#fff;padding:12px 24px;display:flex;gap:24px;align-items:center}
header a{color:#fff;text-decoration:none;font-weight:600}header form{margin-left:auto}
header input{padding:6px 10px;border-radius:6px;border:0;width:280px}
main{padding:20px 24px;max-width:1400px}h1{font-size:20px;margin:0 0 12px}h2{font-size:16px;margin:20px 0 8px}
table{border-collapse:collapse;background:#fff;border:1px solid var(--line);font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:#eef1f5;position:sticky;top:0}td a{color:inherit;text-decoration:none;border-bottom:1px dotted #8a93a6}
td a:hover{background:var(--hl)}.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}
.verified{background:#e3f4ea;color:var(--ok)}.needs_check{background:#fff1d6;color:var(--warn)}.failed{background:#fde4e1;color:var(--bad)}
.card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:14px}
.kv{display:grid;grid-template-columns:160px 1fr;gap:4px 12px}.kv div:nth-child(odd){color:var(--muted)}
img.src{max-width:100%;border:1px solid var(--line);border-radius:4px}.cmp{display:grid;grid-template-columns:1fr 1fr;gap:16px}
td.hl{background:var(--hl);font-weight:700;outline:2px solid #e0a800}.muted{color:var(--muted)}code{font-size:12px}
"""


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8"><title>{e(title)}</title>
<style>{CSS}</style></head><body><header><a href="/">DPR Facts</a>
{''.join(f'<a href="/table/{t}">{t}</a>' for t in FLAT_TABLES)}<a href="/tickets">tickets</a>
<form action="/search"><input name="q" placeholder="Search all documents, e.g. 130+250"></form></header>
<main>{body}</main></body></html>""")


def _badge(v: str) -> str:
    return f'<span class="badge {e(v or "")}">{e((v or "").replace("_", " "))}</span>'


def _cands_html(candidates_json: str) -> str:
    out = []
    for c in json.loads(candidates_json or "[]"):
        out.append(f"<div><b>{e(c['cand_id'])}</b> {e(str(c['value']))} <span class='muted'>{e(c['where'])}</span></div>")
    return "".join(out)


@lru_cache(maxsize=8)
def _wb(path: str):
    return openpyxl.load_workbook(path, data_only=True)


def create_app(db: Path) -> FastAPI:
    app = FastAPI(title="DPR click-to-source viewer")
    store = Store(db)

    def file_path(file_id: str) -> str:
        rows = store.query("SELECT path FROM files WHERE file_id=?", (file_id,))
        if not rows:
            raise HTTPException(404, "file not registered")
        return rows[0]["path"]

    def source_html(s: dict) -> str:
        where = (f"page {s['page']}" if s["page"] else "") + (f" · sheet <b>{e(s['sheet'])}</b> cell <b>{e(s['cell'])}</b>"
                                                              if s["sheet"] else "")
        head = (f"<div class='muted'>{e(s['file_name'])} · {where}"
                f"{' · ' + e(s['section'][:90]) if s['section'] else ''}</div>")
        if s["sheet"] and s["cell"]:
            return head + excel_window(s)
        if s["page"]:
            return head + f'<img class="src" src="/render?source_id={s["id"]}" alt="source page">'
        return head

    def excel_window(s: dict, rows: int = 8, cols: int = 4) -> str:
        wb = _wb(file_path(s["file_id"]))
        names = {n.strip().lower(): n for n in wb.sheetnames}
        ws = wb[names[s["sheet"].strip().lower()]]
        col = column_index_from_string("".join(ch for ch in s["cell"] if ch.isalpha()))
        row = int("".join(ch for ch in s["cell"] if ch.isdigit()))
        c0, c1, r0, r1 = max(1, col - cols), col + cols, max(1, row - rows), row + rows
        out = ["<table><tr><th></th>" + "".join(f"<th>{get_column_letter(c)}</th>" for c in range(c0, c1 + 1)) + "</tr>"]
        for r in range(r0, r1 + 1):
            tds = []
            for c in range(c0, c1 + 1):
                v = ws.cell(r, c).value
                cls = ' class="hl"' if (r, c) == (row, col) else ""
                tds.append(f"<td{cls}>{e(str(v)[:60]) if v is not None else ''}</td>")
            out.append(f"<tr><th>{r}</th>{''.join(tds)}</tr>")
        return "".join(out) + "</table>"

    def fact_card(f: dict) -> str:
        srcs = store.sources(f["id"])
        return f"""<section class="card"><h2>{e(f['field'])} = <code>{e(f['value_raw'])}</code> {_badge(f['verification'])}</h2>
<div class="kv"><div>Record</div><div>{e(f['record_key'])}</div>
<div>Normalised value</div><div>{e(json.dumps(f['value_norm']))} {e(f['unit'] or '')}</div>
<div>How obtained</div><div>{e(f['method'])}</div><div>Check result</div><div>{e(f['reason'] or 'value found at the cited place')}</div>
<div>Chainage system</div><div>{e(f['chainage_system'] or '—')}</div>
{('<div>Superseded by</div><div><a href="/fact/%d">fact %d</a></div>' % (f['superseded_by'], f['superseded_by'])) if f.get('superseded_by') else ''}
</div>{''.join(source_html(s) for s in srcs)}</section>"""

    @app.get("/", response_class=HTMLResponse)
    def index():
        rows = "".join(f"<tr><td><a href='/table/{t}'>{t}</a></td><td>{store.query(f'SELECT COUNT(*) n FROM {t}')[0]['n']}</td></tr>"
                       for t in FLAT_TABLES)
        stat = "".join(f"<tr><td>{e(r['record_type'])}</td><td>{_badge(r['verification'])}</td><td>{r['n']}</td></tr>"
                       for r in store.query("SELECT record_type, verification, COUNT(*) n FROM facts "
                                            "WHERE superseded_by IS NULL GROUP BY 1,2"))
        files = "".join(f"<tr><td>{e(r['name'])}</td><td>{e(r['doc_type'])}</td><td>{r['pages'] or ''}</td></tr>"
                        for r in store.query("SELECT name, doc_type, pages FROM files ORDER BY doc_type"))
        return _page("DPR facts", f"<h1>DPR facts</h1><div class='cmp'><div><h2>Rule-ready tables</h2>"
                     f"<table><tr><th>Table</th><th>Rows</th></tr>{rows}</table><h2>Facts</h2><table><tr><th>Type</th>"
                     f"<th>Status</th><th>Count</th></tr>{stat}</table></div><div><h2>Files</h2><table><tr><th>File</th>"
                     f"<th>Type</th><th>Pages</th></tr>{files}</table></div></div>")

    @app.get("/table/{name}", response_class=HTMLResponse)
    def table(name: str, limit: int = 500):
        if name not in FLAT_TABLES:
            raise HTTPException(404)
        rtype, cols = FLAT_TABLES[name]
        rows = store.query(f'SELECT * FROM "{name}" ORDER BY doc_type, record_key LIMIT ?', (limit,))
        head = "".join(f"<th>{e(c)}</th>" for c in ["doc", "record", *cols, "status"])
        body = []
        for r in rows:
            ids = json.loads(r["fact_ids_json"] or "[]")
            by_field = {f["field"]: f for f in (store.fact(i) for i in ids) if f}
            tds = [f"<td>{e(r['doc_type'])}</td><td>{e(r['record_key'].split(':', 1)[-1])}</td>"]
            for col, fld in cols.items():
                v, f = r.get(col), by_field.get(fld)
                cell = e("" if v is None else str(v))
                tds.append(f"<td><a href='/fact/{f['id']}' title='{e(f['value_raw'])}'>{e(f['value_raw'])}</a></td>"
                           if f else f"<td>{cell}</td>")
            tds.append(f"<td>{_badge(r['min_verification'])}</td>")
            body.append("<tr>" + "".join(tds) + "</tr>")
        return _page(name, f"<h1>{e(name)} <span class='muted'>({len(rows)} rows)</span></h1>"
                     f"<p class='muted'>Click any value to see it highlighted in its source document.</p>"
                     f"<table><tr>{head}</tr>{''.join(body)}</table>")

    @app.get("/fact/{fact_id}", response_class=HTMLResponse)
    def fact(fact_id: int):
        f = store.fact(fact_id)
        if not f:
            raise HTTPException(404)
        siblings = store.query("SELECT id, field, value_raw, verification FROM facts WHERE record_key=? "
                               "AND superseded_by IS NULL ORDER BY id", (f["record_key"],))
        sib = " · ".join(f"<a href='/fact/{s['id']}'>{e(s['field'])}</a>" for s in siblings)
        links = store.query("SELECT * FROM links WHERE key_a=? OR key_b=?", (f["record_key"], f["record_key"]))
        lk = "".join(f"<li>{e(l['key_b'] if l['key_a'] == f['record_key'] else l['key_a'])} "
                     f"<span class='muted'>({e(l['reason'])}, Δ {l['delta_km'] if l['delta_km'] is not None else '—'} km)</span>"
                     f"</li>" for l in links)
        return _page(f["record_key"], f"<h1>{e(f['record_key'])}</h1><p>{sib}</p>{fact_card(f)}"
                     + (f"<div class='card'><b>Same item in other documents</b><ul>{lk}</ul></div>" if lk else ""))

    @app.get("/tickets", response_class=HTMLResponse)
    def tickets():
        rows = store.query("SELECT * FROM tickets ORDER BY id")
        body = "".join(f"<tr><td><a href='/ticket/{t['id']}'>#{t['id']}</a></td><td>{e(t['field'])}</td>"
                       f"<td><code>{e(t['value_raw'])}</code></td><td>{e(t['reason'])}</td><td>{e(t['status'])}</td></tr>"
                       for t in rows)
        return _page("tickets", f"<h1>Re-read tickets <span class='muted'>({len(rows)})</span></h1>"
                     f"<p class='muted'>Values we may have read wrongly. The agent re-reads them; it can only pick "
                     f"values it found in the source.</p><table><tr><th>Ticket</th><th>Field</th><th>Value read</th>"
                     f"<th>Problem</th><th>Outcome</th></tr>{body}</table>")

    @app.get("/ticket/{ticket_id}", response_class=HTMLResponse)
    def ticket(ticket_id: int):
        t = store.query("SELECT * FROM tickets WHERE id=?", (ticket_id,))
        if not t:
            raise HTTPException(404)
        t = t[0]
        steps = "".join(
            f"<tr><td>{a['n']}</td><td>{e(a['tool'])}</td><td><code>{e(a['args_json'])}</code></td>"
            f"<td>{_cands_html(a['candidates_json'])}</td>"
            f"<td>{e(a['note'] or '')}</td></tr>"
            for a in store.query("SELECT * FROM ticket_attempts WHERE ticket_id=? ORDER BY n", (ticket_id,)))
        orig = store.fact(t["fact_id"]) if t["fact_id"] else None
        new = store.fact(t["resolution_fact_id"]) if t["resolution_fact_id"] else None
        return _page(f"ticket {ticket_id}", f"<h1>Ticket #{ticket_id}: {e(t['status'])}</h1>"
                     f"<p>Problem: <b>{e(t['reason'])}</b> on <code>{e(t['value_raw'])}</code></p>"
                     f"<h2>Attempts</h2><table><tr><th>#</th><th>Tool</th><th>Args</th><th>Candidates found</th>"
                     f"<th>Note</th></tr>{steps}</table><div class='cmp'>"
                     + (f"<div><h2>As first read</h2>{fact_card(orig)}</div>" if orig else "")
                     + (f"<div><h2>After re-read</h2>{fact_card(new)}</div>" if new else "") + "</div>")

    @app.get("/area")
    def area(file_id: str, page: int = Query(..., ge=1), x0: float = 0, y0: float = 0, x1: float = 0, y1: float = 0,
             pad: float = Query(110, ge=0, le=600)):
        """A page with one box highlighted (an assistant citation): the file must be registered, the box is clamped."""
        doc = pymupdf.open(file_path(file_id))
        try:
            if page > doc.page_count:
                raise HTTPException(404)
            pg = doc[page - 1]
            rot = pg.rotation
            pg.set_rotation(0)
            r = pymupdf.Rect(x0, y0, x1, y1) & pg.rect
            clip = None
            if not r.is_empty:
                a = pg.add_rect_annot(r + (-2, -2, 2, 2))
                a.set_colors(stroke=(0.88, 0.66, 0), fill=(1, 0.88, 0.4))
                a.set_opacity(0.45); a.set_border(width=1.5); a.update()
                if pg.rect.width * pg.rect.height > 700_000:
                    clip = (r + (-pad, -pad, pad, pad)) & pg.rect
            png = pg.get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0).prerotate(rot), clip=clip, annots=True).tobytes("png")
        finally:
            doc.close()
        return Response(png, media_type="image/png")

    @app.get("/render")
    def render(source_id: int, pad: float = Query(110, ge=0, le=600), dpi: int = Query(150, ge=36, le=300),
               full: bool = False):
        rows = store.query("SELECT * FROM sources WHERE id=?", (source_id,))
        if not rows or not rows[0]["page"]:
            raise HTTPException(404)
        s = rows[0]
        doc = pymupdf.open(file_path(s["file_id"]))
        try:
            page = doc[s["page"] - 1]
            rot = page.rotation
            page.set_rotation(0)  # text boxes are in unrotated page space; draw there, rotate the picture back
            clip = None
            if s["x0"] is not None:
                r = pymupdf.Rect(s["x0"], s["y0"], s["x1"], s["y1"])
                a = page.add_rect_annot(r + (-2, -2, 2, 2))
                a.set_colors(stroke=(0.88, 0.66, 0), fill=(1, 0.88, 0.4))
                a.set_opacity(0.45); a.set_border(width=1.5); a.update()
                big = page.rect.width * page.rect.height > 700_000  # A3 drawings: crop around the value
                if big and not full:
                    clip = (r + (-pad, -pad, pad, pad)) & page.rect
                    dpi = max(dpi, 260)  # drawing labels are tiny: zoom in (still <= 300)
            mat = pymupdf.Matrix(dpi / 72, dpi / 72).prerotate(rot)
            png = page.get_pixmap(matrix=mat, clip=clip, annots=True).tobytes("png")
        finally:
            doc.close()
        return Response(png, media_type="image/png")

    @app.get("/compare", response_class=HTMLResponse)
    def compare(a: int, b: int):
        fa, fb = store.fact(a), store.fact(b)
        if not fa or not fb:
            raise HTTPException(404)
        return _page("compare", f"<h1>Side by side</h1><div class='cmp'>{fact_card(fa)}{fact_card(fb)}</div>")

    @app.get("/search", response_class=HTMLResponse)
    def search(q: str = Query(..., min_length=1)):
        safe = '"' + q.replace('"', '""') + '"'
        hits = store.search(safe, limit=50)
        names = {r["file_id"]: r["name"] for r in store.query("SELECT file_id, name FROM files")}
        items = "".join(f"<div class='card'><div class='muted'>{e(names.get(h['file_id'], h['file_id']))} · page "
                        f"{h['page']} {_badge(h['verification']) if h['verification'] != 'verified' else ''}</div>"
                        f"{e(h['text'][:600])}</div>" for h in hits)
        return _page(f"search {q}", f"<h1>Search: {e(q)} <span class='muted'>({len(hits)})</span></h1>{items}")

    app.state.store = store
    return app
