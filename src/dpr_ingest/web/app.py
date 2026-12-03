"""Officer dashboard: one FastAPI app, server-rendered pages, part 1's viewer mounted at /data."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ..rules.appdb import AppDB
from ..rules.engine import findings, fmt_ch, latest_run, outcomes, run_rules
from ..rules.model import SEVERITIES, load_catalogue
from ..store import Store
from ..viewer.app import create_app as create_viewer

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=str(HERE / "templates"))
templates.env.filters["ch"] = fmt_ch
templates.env.globals["severities"] = SEVERITIES


def safe_next(target: str) -> str:
    """Only same-site paths: no scheme/host, no backslashes or control characters (open-redirect guard)."""
    from urllib.parse import urlsplit
    t = target or ""
    if not t.startswith("/") or "\\" in t or any(ord(ch) < 32 for ch in t):
        return "/"
    parts = urlsplit(t)
    if parts.scheme or parts.netloc or t.startswith("//"):
        return "/"
    return t


class Ctx:
    """Shared state handed to route modules."""

    def __init__(self, app_db: Path, out_dir: Path):
        self.app = AppDB(app_db)
        self.out_dir = Path(out_dir)
        self.app.seed_rules(load_catalogue())
        self.app.sync_catalogue(load_catalogue())
        self._viewers: dict[str, FastAPI] = {}

    def project(self) -> dict | None:
        return self.app.current_project()

    def viewer(self) -> FastAPI | None:
        p = self.project()
        if not p or not Path(p["package_db"]).exists():
            return None
        key = p["package_db"]
        if key not in self._viewers:
            self._viewers[key] = create_viewer(Path(key))
        return self._viewers[key]

    def officer(self, request: Request) -> str:
        return (request.cookies.get("officer") or "").strip()

    def page(self, request: Request, template: str, nav: str, title: str, **kw) -> HTMLResponse:
        p = self.project()
        open_crit = 0
        if p:
            open_crit = sum(1 for f in findings(self.app, project_id=p["project_id"])
                            if f["status"] == "open" and (f.get("edited_severity") or f["severity"]) == "Critical")
        return templates.TemplateResponse(request, template, {
            "nav": nav, "title": title, "project": p, "projects": self.app.projects(), "officer": self.officer(request),
            "open_critical": open_crit, "flash": request.query_params.get("msg"), **kw})


class _ViewerProxy:
    """ASGI app that forwards /data/* to the part 1 viewer of the current project."""

    def __init__(self, ctx: Ctx):
        self.ctx = ctx

    async def __call__(self, scope, receive, send):
        v = self.ctx.viewer()
        if v is None:
            resp = HTMLResponse("<p>No project data yet. Upload a package on the Project screen.</p>", 404)
            return await resp(scope, receive, send)
        return await v(scope, receive, send)


# ---------------- overview helpers ----------------
def road_model(fs: list[dict], limits: list[float], name: str) -> dict:
    w, h, x0, x1, ry, rh = 1200, 150, 130, 1185, 52, 34
    if limits:
        lo, hi = float(limits[0]), float(limits[1])
    else:  # the DPR states no range: span the findings' chainages
        kms = [f["chainage_km"] for f in fs if f.get("chainage_km") is not None]
        lo, hi = (float(min(kms)), float(max(kms))) if kms else (0.0, 10.0)
        if hi - lo < 1:
            lo, hi = lo - 0.5, lo + 0.5
    sx = lambda km: x0 + (km - lo) / (hi - lo) * (x1 - x0)
    first5 = int(lo // 5 + 1) * 5
    stones = [{"x": round(sx(k), 1), "km": k} for k in range(first5, int(hi) + 1, 5)]
    ticks = [round(sx(k), 1) for k in range(int(lo) + 1, int(hi) + 1)]
    markers, lanes = [], {}
    for f in fs:
        km = f["chainage_km"]
        if f["status"] != "open" or km is None or not (lo - 1 <= km <= hi + 1):
            continue
        sev = f.get("edited_severity") or f["severity"]
        top = sev in ("Critical", "Major")
        x = round(sx(min(max(km, lo), hi)), 1)
        lane = lanes.setdefault((top, round(x / 9)), 0)  # stack marks that would overlap
        lanes[(top, round(x / 9))] += 1
        y = (ry - 10 - lane * 9) if top else (ry + rh + 36 + lane * 9)
        if y < 20 or y > h - 14:
            continue
        markers.append({"id": f["id"], "x": x, "y": y, "r": 5 if sev in ("Critical", "Major") else 3.5, "sev": sev,
                        "label": f"{sev}: {f.get('edited_title') or f['title']} at {fmt_ch(km)}"})
    return {"w": w, "h": h, "x0": x0, "x1": x1, "ry": ry, "rh": rh, "stones": stones, "ticks": ticks,
            "markers": markers, "title": name, "from_label": fmt_ch(lo), "to_label": fmt_ch(hi)}


def package_summary(st: Store) -> dict:
    from ..coverage import expected_docs
    files = st.query("SELECT doc_type, pages, notes FROM files")
    have = {f["doc_type"] for f in files}
    req = [d["doc_type"] for d in expected_docs() if d["required"]]
    facts = st.query("SELECT verification, COUNT(*) n FROM facts WHERE superseded_by IS NULL GROUP BY 1")
    by = {r["verification"]: r["n"] for r in facts}
    total = sum(by.values()) or 1
    pics = sum(len(json.loads(f["notes"] or "{}").get("scanned_pages") or []) for f in files)
    return {"files": len(files), "pages": sum(f["pages"] or 0 for f in files), "facts": sum(by.values()),
            "verified_pct": round(100 * by.get("verified", 0) / total, 1), "needs_check": by.get("needs_check", 0),
            "docs_expected": len(req), "docs_found": len([d for d in req if d in have]),
            "missing": [d for d in req if d not in have], "picture_pages": pics}


def create_dashboard(app_db: Path, out_dir: Path) -> FastAPI:
    ctx = Ctx(Path(app_db), Path(out_dir))
    web = FastAPI(title="DPR Review")
    web.state.ctx = ctx
    web.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    @web.middleware("http")
    async def need_name(request: Request, call_next):
        path = request.url.path
        if ctx.officer(request) or path.startswith(("/static", "/officer", "/data", "/project/status")):
            return await call_next(request)
        if request.method == "GET":
            return templates.TemplateResponse(request, "officer.html", {"next": str(request.url.path)})
        return HTMLResponse("Enter your name first.", status_code=401)

    @web.get("/officer", response_class=HTMLResponse)
    def officer_form(request: Request):
        return templates.TemplateResponse(request, "officer.html", {"next": "/"})

    @web.post("/officer")
    def officer_set(officer: str = Form(...), next: str = Form("/")):
        r = RedirectResponse(safe_next(next), status_code=303)
        r.set_cookie("officer", officer.strip()[:80], httponly=True, samesite="lax")
        return r

    @web.get("/", response_class=HTMLResponse)
    def overview(request: Request):
        p = ctx.project()
        if not p:
            return ctx.page(request, "overview.html", "overview", "Overview")
        pid = p["project_id"]
        fs = findings(ctx.app, project_id=pid)
        settings = ctx.app.get_settings(pid)
        open_counts = {s: 0 for s in SEVERITIES}
        conf_counts = {c: 0 for c in ("green", "orange", "red")}
        cats: dict[str, dict] = {}
        for f in fs:
            sev = f.get("edited_severity") or f["severity"]
            c = cats.setdefault(f["category"], {"name": f["category"], "open": 0, "reviewed": 0, "total": 0,
                                                "by": {s: 0 for s in SEVERITIES}})
            c["total"] += 1
            c["by"][sev] += 1
            if f["status"] == "open":
                open_counts[sev] += 1
                conf_counts[f.get("confidence") or "orange"] += 1
                c["open"] += 1
            else:
                c["reviewed"] += 1
        for c in cats.values():
            c["title"] = ", ".join(f"{n} {s}" for s, n in c["by"].items() if n)
        run_id = latest_run(ctx.app, pid)
        run = ctx.app.q("SELECT finished_at FROM runs WHERE run_id=?", (run_id,))[0] if run_id else {}
        changes = ctx.app.q("SELECT COUNT(*) n FROM rules WHERE created_at > ? AND author <> 'system'",
                            (run.get("finished_at") or "",))[0]["n"] if run_id else 0
        st = Store(p["package_db"])
        rules = ctx.app.current_rules()
        from .routes_checks import checks_summary
        return ctx.page(request, "overview.html", "overview", "Overview",
                        checks=checks_summary(outcomes(ctx.app, project_id=pid)),
                        road=road_model(fs, settings["limits_km"], p["name"]), open_counts=open_counts,
                        conf_counts=conf_counts,
                        categories=sorted(cats.values(), key=lambda c: -c["total"]),
                        pkg=package_summary(st), last_run_at=(run.get("finished_at") or "").replace("T", " ")[:16],
                        rule_changes=changes, rules_on=sum(r.enabled for r in rules), rules_total=len(rules),
                        reviewed=sum(1 for f in fs if f["status"] != "open"), total=len(fs))

    from . import (routes_assistant, routes_checks, routes_export, routes_findings, routes_project,  # noqa: E402
                   routes_rules)
    for mod in (routes_findings, routes_checks, routes_rules, routes_project, routes_export, routes_assistant):
        mod.register(web, ctx)
    web.mount("/data", _ViewerProxy(ctx))
    return web


def bootstrap(app_db: Path, out_dir: Path) -> None:
    """First start: register the sample package (if built) as a project and run the rules."""
    app = AppDB(app_db)
    app.seed_rules(load_catalogue())
    changed = app.sync_catalogue(load_catalogue())
    pkg = Path(out_dir) / "nh753b.db"
    if not app.projects() and pkg.exists():
        pid = app.add_project("Sample DPR package", Path(out_dir), pkg)
        run_rules(app, pid, "first start")
        return
    p = app.current_project()
    if p:  # rules updated, or the last run is from before every check reported its outcome: re-run once
        run_id = latest_run(app, p["project_id"])
        stale = run_id is None or not app.q("SELECT 1 FROM rule_outcomes WHERE run_id=? LIMIT 1", (run_id,))
        if changed or stale:
            run_rules(app, p["project_id"], "catalogue updated" if changed else "first run with check outcomes")


def qs(**kw) -> str:
    return "&".join(f"{k}={quote(str(v))}" for k, v in kw.items() if v not in (None, ""))


templates.env.globals["qs"] = qs
