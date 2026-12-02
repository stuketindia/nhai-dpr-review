"""Officer assistant page: one chat per project and officer; each question may carry tags (document, group, check,
finding). Spec: docs/superpowers/specs/2026-12-02-officer-assistant-design.md"""
from __future__ import annotations

import re
from urllib.parse import quote

from fastapi import Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from markupsafe import Markup, escape

from .. import llm as L
from ..assistant import Scope, answer, window, words
from ..rules.engine import findings
from ..store import Store

MAX_QUESTION = 1000
SNIPPET = 420


def cite_html(text: str, msg_id: int) -> Markup:
    """The answer text, escaped, with [P1] markers turned into links to the citation below it."""
    out = str(escape(text or ""))
    return Markup(re.sub(r"\[([PFX]\d+)\]", lambda m: f'<a class="cite" href="#m{msg_id}-{m.group(1)}">{m.group(1)}</a>',
                         out))


def _sources_summary(ev, question: str) -> dict:
    """What the officer sees when no written answer can be given: the top passages, facts and findings."""
    return {"passages": [{"file_name": p["file_name"], "page": p["page"], "file_id": p["file_id"],
                          "bbox": list(p["bbox"]) if p.get("bbox") else None,
                          "text": window(p["text"], words(question), SNIPPET)} for p in ev.passages[:5]],
            "facts": [{"fact_id": f["id"], "field": f["field"], "value": f["value_raw"], "file_name": f["file_name"],
                       "page": f["page"], "sheet": f["sheet"], "cell": f["cell"]} for f in ev.facts[:6]],
            "findings": [{"id": x["id"], "rule_id": x["rule_id"], "title": x.get("edited_title") or x["title"]}
                         for x in ev.findings[:5]]}


def tag_options(st: Store, fs: list[dict], catalogue) -> list[dict]:
    out = [{"tag": f"doc:{r['file_id']}", "label": f"Document: {r['name']}"}
           for r in st.query("SELECT file_id, name FROM files ORDER BY name")]
    out += [{"tag": f"group:{c}", "label": f"Group: {c}"} for c in sorted({r.category for r in catalogue})]
    out += [{"tag": f"check:{r.rule_id}", "label": f"Check: {r.rule_id} ({r.title})"} for r in catalogue if r.enabled]
    out += [{"tag": f"finding:{f['id']}", "label": f"Finding #{f['id']}: {f.get('edited_title') or f['title']}"}
            for f in fs]
    return out


def register(web, ctx) -> None:

    def world():
        p = ctx.project()
        if not p:
            return None
        return p, Store(p["package_db"]), findings(ctx.app, project_id=p["project_id"]), ctx.app.current_rules()

    @web.get("/assistant", response_class=HTMLResponse)
    def assistant_page(request: Request, tag: list[str] = Query(default=[]), tags: str = ""):
        w = world()
        if w is None:
            return ctx.page(request, "assistant.html", "assistant", "Assistant", messages=[], options=[], preset=[])
        p, st, fs, cat = w
        wanted = list(tag or []) + [t for t in tags.split(",") if t.strip()]
        preset = Scope.parse(wanted, st, fs, cat).labels
        msgs = ctx.app.chat(p["project_id"], ctx.officer(request))
        for m in msgs:
            if m["role"] == "assistant":
                m["html"] = cite_html(m["text"], m["id"])
        return ctx.page(request, "assistant.html", "assistant", "Assistant", messages=msgs,
                        options=tag_options(st, fs, cat), preset=preset, has_key=L.get_llm() is not None)

    @web.post("/assistant/ask")
    def ask(request: Request, question: str = Form(""), tags: str = Form("")):
        w = world()
        question = question.strip()[:MAX_QUESTION]
        if w is None or not question:
            return RedirectResponse("/assistant", status_code=303)
        p, st, fs, cat = w
        officer = ctx.officer(request)
        scope = Scope.parse([t for t in tags.split(",")], st, fs, cat)
        past = ctx.app.chat(p["project_id"], officer)
        history = [(a["text"], b["text"]) for a, b in zip(past, past[1:])
                   if a["role"] == "user" and b["role"] == "assistant" and b["status"] != "sources_only"]
        reply = answer(st, L.get_llm(), fs, cat, question, scope, history=history)
        pid = p["project_id"]
        ctx.app.add_chat(pid, officer, "user", question, scope.tags)
        ctx.app.add_chat(pid, officer, "assistant", reply.text or "", scope.tags, reply.status, reply.citations,
                         _sources_summary(reply.evidence, question))
        q = ",".join(scope.tags)
        return RedirectResponse(f"/assistant?tags={quote(q)}#last" if q else "/assistant#last", status_code=303)

    @web.post("/assistant/clear")
    def clear(request: Request):
        p = ctx.project()
        if p:
            ctx.app.clear_chat(p["project_id"], ctx.officer(request))
        return RedirectResponse("/assistant", status_code=303)
