"""Project screen: upload a DPR package (files or zip) and run it; project settings; switching projects; search."""
from __future__ import annotations

import math
import sqlite3
import re
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath

import yaml
from fastapi import Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from .. import names
from ..inventory import SUPPORTED
from ..rules.engine import run_rules
from ..store import Store

MAX_UPLOAD_BYTES = 2_500_000_000  # whole package, unzipped
MAX_FILES = 2000
TERRAINS = ("plain_rolling", "mountainous", "steep")
JOBS: dict[str, dict] = {}
INGEST_LOCK = threading.Lock()  # one package parsed at a time; officers keep working meanwhile


class UnsafeArchive(ValueError):
    pass


class Budget:
    """One size/file budget for the whole upload request, across every file and archive in it."""

    def __init__(self):
        self.bytes = 0
        self.files = 0

    def take(self, nbytes: int = 0, nfiles: int = 0) -> None:
        self.bytes += nbytes
        self.files += nfiles
        if self.bytes > MAX_UPLOAD_BYTES:
            raise UnsafeArchive("unsafe upload: package too large when unpacked")
        if self.files > MAX_FILES:
            raise UnsafeArchive(f"unsafe upload: more than {MAX_FILES} files")


def new_project_folder(out_dir: Path, name: str) -> Path:
    folder = Path(out_dir) / "projects" / f"{time.strftime('%Y%m%d-%H%M%S')}-{_slug(name)}-{uuid.uuid4().hex[:8]}"
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def _bounded_copy(src, dst, budget: Budget) -> None:
    while chunk := src.read(1 << 20):
        budget.take(nbytes=len(chunk))  # count bytes actually written, not the declared size
        dst.write(chunk)


def safe_extract(zf: zipfile.ZipFile, dest: Path, budget: Budget | None = None) -> list[Path]:
    """Extract only plain files that stay inside dest; refuse the whole archive otherwise (zip-slip, bombs)."""
    budget = budget or Budget()
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if budget.files + len(infos) > MAX_FILES:
        raise UnsafeArchive(f"unsafe archive: more than {MAX_FILES} files")
    if budget.bytes + sum(i.file_size for i in infos) > MAX_UPLOAD_BYTES:
        raise UnsafeArchive("unsafe archive: too large when unpacked")
    dest = dest.resolve()
    plan = []
    for i in infos:
        p = PurePosixPath(i.filename.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts or (i.external_attr >> 16) & 0o170000 == 0o120000:
            raise UnsafeArchive(f"unsafe archive entry: {i.filename}")
        target = (dest / Path(*p.parts)).resolve()
        if dest not in target.parents:
            raise UnsafeArchive(f"unsafe archive entry: {i.filename}")
        plan.append((i, target))
    out = []
    for i, target in plan:
        if target.suffix.lower() not in SUPPORTED:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        budget.take(nfiles=1)
        with zf.open(i) as src, open(target, "wb") as dst:
            _bounded_copy(src, dst, budget)
        out.append(target)
    return out


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:40] or "package"


def register(web, ctx) -> None:
    def run_job(job: str, name: str, folder: Path, officer: str, use_ai: bool = False) -> None:
        from ..pipeline import run
        st = JOBS[job]
        try:
            st.update(stage="Reading files", detail="parsing, checking every value at its source")
            pkg = folder / "package.db"
            with INGEST_LOCK:  # not the app DB lock: parsing touches only this package's own DB
                run(folder / "files", pkg, out_dir=folder, use_llm=use_ai)  # AI only when the officer asked
            st.update(stage="Checking rules", detail="")
            pid = ctx.app.add_project(name, folder, pkg, make_current=False)  # never switch under an open form
            run_rules(ctx.app, pid, f"package uploaded by {officer}")
            st.update(stage="Done", done=True, project_id=pid)
        except Exception as exc:  # noqa: BLE001 — reported to the officer on the screen
            st.update(stage="Failed", error=f"{type(exc).__name__}: {exc}"[:300], done=False)

    @web.get("/project", response_class=HTMLResponse)
    def project_page(request: Request, job: str = ""):
        p = ctx.project()
        runs = ctx.app.q("SELECT run_id, started_at, triggered_by, counts_json FROM runs WHERE project_id=? "
                         "ORDER BY run_id DESC LIMIT 10", (p["project_id"],)) if p else []
        return ctx.page(request, "project.html", "project", "Project", job=job if job in JOBS else "",
                        settings=ctx.app.get_settings(p["project_id"]) if p else {}, runs=runs,
                        name_suggestions=name_suggestions(p),
                        settings_history=ctx.app.settings_history(p["project_id"])[:8] if p else [])

    @web.post("/project/upload")
    async def upload(request: Request):
        form = await request.form()
        name = (form.get("name") or "").strip() or "DPR package"
        files: list[UploadFile] = [f for f in form.getlist("files") if hasattr(f, "filename") and f.filename]
        if not files:
            return HTMLResponse("Choose at least one file or a .zip of the package.", status_code=400)
        folder = new_project_folder(ctx.out_dir, name)
        dest = folder / "files"
        dest.mkdir()
        budget = Budget()
        try:
            for f in files:
                data = await f.read()
                fname = PurePosixPath(f.filename.replace("\\", "/")).name
                if fname.lower().endswith(".zip"):
                    import io
                    with zipfile.ZipFile(io.BytesIO(data)) as zf:
                        safe_extract(zf, dest, budget)
                elif Path(fname).suffix.lower() in SUPPORTED:
                    budget.take(nbytes=len(data), nfiles=1)
                    (dest / fname).write_bytes(data)
        except (UnsafeArchive, zipfile.BadZipFile) as exc:
            shutil.rmtree(folder, ignore_errors=True)
            return HTMLResponse(f"Upload refused: {exc}", status_code=400)
        if not any(dest.rglob("*")):
            shutil.rmtree(folder, ignore_errors=True)
            return HTMLResponse("No supported files found (PDF, Excel, PowerPoint, KMZ, images).", status_code=400)
        job = uuid.uuid4().hex[:12]
        JOBS[job] = {"stage": "Queued", "detail": "", "done": False, "error": "", "project_id": None}
        use_ai = form.get("use_ai") == "on"
        threading.Thread(target=run_job, args=(job, name, folder, ctx.officer(request), use_ai), daemon=True).start()
        return RedirectResponse(f"/project?job={job}", status_code=303)

    @web.get("/project/status/{job}")
    def status(job: str):
        return JSONResponse(JOBS.get(job, {"stage": "Unknown job", "done": False, "error": "unknown job"}))

    @web.post("/project/settings")
    async def settings(request: Request):
        form = await request.form()
        p = ctx.project()
        reason = (form.get("reason") or "").strip()
        if p and form.get("project_id") and form.get("project_id") != str(p["project_id"]):
            return HTMLResponse("The current project changed since this form was opened. Reload and try again.",
                                status_code=409)
        if not p or not reason:
            return HTMLResponse("Say why the settings are changing (it is kept in the history).", status_code=400)
        cur = ctx.app.get_settings(p["project_id"])
        terrain = form.get("terrain", cur["terrain"])
        if terrain not in TERRAINS:
            return HTMLResponse(f"Terrain must be one of {', '.join(TERRAINS)}.", status_code=400)
        new = {"terrain": terrain}
        try:
            for k in ("ruling_speed", "min_speed"):
                if form.get(k):
                    v = float(form.get(k))
                    if not math.isfinite(v) or not 10 <= v <= 150:
                        raise ValueError(f"{k} must be between 10 and 150 km/h")
                    new[k] = int(v)
            if form.get("limit_from") and form.get("limit_to"):
                a, b = float(form.get("limit_from")), float(form.get("limit_to"))
                if not (math.isfinite(a) and math.isfinite(b) and 0 <= a < b <= 3000):
                    raise ValueError("chainage limits must be finite, 'from' below 'to', within 0–3000 km")
                new["limits_km"] = [a, b]
        except (ValueError, OverflowError) as exc:
            return HTMLResponse(f"Settings not saved: {exc}", status_code=400)
        for k, v in new.items():
            if v != cur.get(k):
                ctx.app.save_setting(p["project_id"], k, v, ctx.officer(request), reason)
        run_rules(ctx.app, p["project_id"], f"settings changed by {ctx.officer(request)}")
        return RedirectResponse("/project?msg=Settings saved; findings updated.", status_code=303)

    @web.post("/project/names/approve")
    async def approve_name(request: Request):
        """The officer confirms a name the recovery agent suggested; the next read of the package uses it as a
        normal name (green), and the approval is kept in the settings history."""
        form = await request.form()
        p = ctx.project()
        if p and form.get("project_id") and form.get("project_id") != str(p["project_id"]):
            return HTMLResponse("The current project changed since this page was opened. Reload and try again.",
                                status_code=409)
        reason = (form.get("reason") or "").strip()
        if not p or not reason:
            return HTMLResponse("Say why this name is right (it is kept in the history).", status_code=400)
        try:
            sid = int(form.get("suggestion_id") or "")
        except ValueError:
            return HTMLResponse("Unknown suggestion.", status_code=404)
        row = next((r for r in name_suggestions(p) if r["id"] == sid), None)
        if row is None or (row["key"] not in names.vocab() and row["key"] != "doc_type"):
            return HTMLResponse("Unknown suggestion.", status_code=404)
        path = Path(p["folder"]) / "approved_names.yaml"
        data = (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}
        if row["key"] == "doc_type":  # what kind of document one file is (by its content fingerprint)
            data[f"doc_type:{row['file_id']}"] = [row["label"]]
        else:
            labels = [str(x) for x in data.get(row["key"], [])]
            if row["label"] not in labels:
                labels.append(row["label"])
            data[row["key"]] = labels
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=True))
        ctx.app.save_setting(p["project_id"], f"name:{row['key']}", row["label"], ctx.officer(request), reason)
        return RedirectResponse("/project?msg=Name approved. It is used as a normal name the next time the package "
                                "is read.", status_code=303)

    @web.post("/project/switch")
    async def switch(request: Request):
        form = await request.form()
        try:
            pid = int(form.get("project_id"))
        except (TypeError, ValueError):
            return RedirectResponse("/", status_code=303)
        if any(p["project_id"] == pid for p in ctx.app.projects()):
            ctx.app.set_current(pid)
        return RedirectResponse("/", status_code=303)

    @web.get("/search", response_class=HTMLResponse)
    def search(request: Request, q: str = ""):
        p = ctx.project()
        hits = []
        if q.strip() and p:
            st = Store(p["package_db"])
            names = {r["file_id"]: r["name"] for r in st.query("SELECT file_id, name FROM files")}
            for h in st.search('"' + q.replace('"', '""') + '"', limit=40):
                h["file"] = names.get(h["file_id"], h["file_id"])
                hits.append(h)
        return ctx.page(request, "search.html", "search", "Search", q=q, hits=hits)


def name_suggestions(p: dict | None) -> list[dict]:
    """Names the recovery agent suggested for this project's package (read-only), with what each is for and whether
    it is already approved."""
    if not p or not p.get("package_db") or not Path(p["package_db"]).exists():
        return []
    con = sqlite3.connect(f"file:{p['package_db']}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in con.execute("SELECT * FROM alias_suggestions WHERE status='suggested' ORDER BY id")]
    except sqlite3.Error:
        rows = []
    finally:
        con.close()
    path = Path(p["folder"]) / "approved_names.yaml" if p.get("folder") else None
    approved = (yaml.safe_load(path.read_text()) or {}) if path and path.exists() else {}
    for r in rows:
        if r["key"] == "doc_type":
            r["describe"] = "what kind of document this file is"
            r["approved"] = r["label"] in (approved.get(f"doc_type:{r['file_id']}") or [])
        else:
            r["describe"] = names.vocab().get(r["key"], {}).get("describe", r["key"])
            r["approved"] = r["label"] in (approved.get(r["key"]) or [])
    return rows
