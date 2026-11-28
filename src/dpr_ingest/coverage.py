"""Part 1's own 'what's missing' at file/table level, plus counts by verification status."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .store import Store


def expected_docs() -> list[dict]:
    return yaml.safe_load((Path(__file__).parent / "expected_docs.yaml").read_text())


def coverage(store: Store, unreadable_pages: list[dict], llm_status: str, extra: dict | None = None) -> dict:
    files = store.query("SELECT file_id, name, doc_type, pages, text_pages FROM files")
    docs = []
    for e in expected_docs():
        found = [f["name"] for f in files if f["doc_type"] == e["doc_type"]]
        docs.append({"doc_type": e["doc_type"], "label": e["label"], "required": e["required"],
                     "found": bool(found), "files": found})
    by_status: dict[str, dict[str, int]] = {}
    for r in store.query("SELECT record_type, verification, COUNT(*) n FROM facts WHERE superseded_by IS NULL "
                         "GROUP BY record_type, verification"):
        by_status.setdefault(r["record_type"], {"verified": 0, "needs_check": 0, "failed": 0})[r["verification"]] = r["n"]
    tables = {t: store.query(f'SELECT COUNT(*) n FROM "{t}"')[0]["n"]
              for t in ("structures", "tcs_segments", "h_curves", "v_curves", "boq_items", "cost_summary",
                        "design_params")}
    return {
        "documents": docs,
        "missing_required": [d["doc_type"] for d in docs if d["required"] and not d["found"]],
        "unknown_files": [f["name"] for f in files if f["doc_type"] == "unknown"],
        "unreadable_pages": unreadable_pages,
        "facts_by_status": by_status,
        "rows_by_table": tables,
        "rejections": store.query("SELECT COUNT(*) n FROM rejections")[0]["n"],
        "rejections_by_reason": {r["reason"]: r["n"] for r in store.query(
            "SELECT reason, COUNT(*) n FROM rejections GROUP BY reason")},
        "links": store.query("SELECT COUNT(*) n FROM links")[0]["n"],
        "chunks": store.query("SELECT COUNT(*) n FROM chunks")[0]["n"],
        "llm": llm_status,
        **(extra or {}),
    }


def write_reports(cov: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "coverage.json").write_text(json.dumps(cov, indent=2))
    md = ["# Ingestion coverage", "", f"AI model: **{cov['llm']}**", "", "## Documents", "",
          "| Document | Required | Found | Files |", "|---|---|---|---|"]
    for d in cov["documents"]:
        md.append(f"| {d['label']} | {'yes' if d['required'] else 'no'} | {'✅' if d['found'] else '❌'} | "
                  f"{', '.join(d['files'])} |")
    md += ["", f"Missing required: {', '.join(cov['missing_required']) or 'none'}", "",
           "## Rule-ready tables", "", "| Table | Rows |", "|---|---|"]
    md += [f"| {t} | {n} |" for t, n in cov["rows_by_table"].items()]
    md += ["", "## Facts by verification", "", "| Record type | verified | needs_check |", "|---|---|---|"]
    md += [f"| {rt} | {s['verified']} | {s['needs_check']} |" for rt, s in sorted(cov["facts_by_status"].items())]
    md += ["", f"Rejected values (never stored as facts): {cov['rejections']} {cov['rejections_by_reason']}",
           f"Cross-document links: {cov['links']}", f"Search chunks: {cov['chunks']}",
           f"Pages read only as images (OCR {'done' if cov['llm'] == 'used' else 'skipped'}): "
           f"{len(cov['unreadable_pages'])}"]
    for k in ("tickets", "elapsed_s"):
        if k in cov:
            md.append(f"{k}: {cov[k]}")
    (out_dir / "coverage.md").write_text("\n".join(md) + "\n")
