"""Export screen: observation letter (.docx) and findings register (.xlsx)."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from ..rules.engine import findings
from ..rules.export import letter_docx, register_xlsx

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def register(web, ctx) -> None:
    @web.get("/export", response_class=HTMLResponse)
    def export_page(request: Request):
        p = ctx.project()
        fs = findings(ctx.app, project_id=p["project_id"]) if p else []
        counts = {s: sum(1 for f in fs if f["status"] == s) for s in ("accepted", "edited", "rejected", "open")}
        return ctx.page(request, "export.html", "export", "Export", counts=counts, total=len(fs))

    @web.get("/export/letter.docx")
    def letter(request: Request):
        p = ctx.project()
        if not p:
            return HTMLResponse("No project.", status_code=404)
        return Response(letter_docx(ctx.app, p["project_id"], officer=ctx.officer(request)), media_type=DOCX,
                        headers={"Content-Disposition": 'attachment; filename="observations.docx"'})

    @web.get("/export/register.xlsx")
    def register_x(request: Request):
        p = ctx.project()
        if not p:
            return HTMLResponse("No project.", status_code=404)
        return Response(register_xlsx(ctx.app, p["project_id"]), media_type=XLSX,
                        headers={"Content-Disposition": 'attachment; filename="findings-register.xlsx"'})
