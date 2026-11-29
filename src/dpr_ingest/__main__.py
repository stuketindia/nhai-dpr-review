"""CLI.

  uv run python -m dpr_ingest run data/extracted --db out/nh753b.db [--no-llm] [--no-agent]
  uv run python -m dpr_ingest view --db out/nh753b.db [--port 8765]
  uv run python -m dpr_ingest dashboard [--app-db out/app.db] [--port 8800]
  uv run python -m dpr_ingest gold-template --db out/nh753b.db
  uv run python -m dpr_ingest score out/gold_filled.xlsx --db out/nh753b.db
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(prog="dpr_ingest")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("folder"); r.add_argument("--db", default="out/nh753b.db")
    r.add_argument("--out", default="out"); r.add_argument("--no-llm", action="store_true")
    r.add_argument("--no-agent", action="store_true")
    v = sub.add_parser("view"); v.add_argument("--db", default="out/nh753b.db"); v.add_argument("--port", type=int, default=8765)
    dsh = sub.add_parser("dashboard"); dsh.add_argument("--app-db", default="out/app.db")
    dsh.add_argument("--out", default="out"); dsh.add_argument("--port", type=int, default=8800)
    g = sub.add_parser("gold-template"); g.add_argument("--out", default="out"); g.add_argument("--db", default="out/nh753b.db")
    s = sub.add_parser("score"); s.add_argument("gold"); s.add_argument("--db", default="out/nh753b.db")
    s.add_argument("--out", default="out")
    a = ap.parse_args()

    if a.cmd == "run":
        from .pipeline import run
        agent = None
        if not a.no_agent:
            try:
                from .agent.runner import run_agent as agent
            except ImportError:
                agent = None
        cov = run(Path(a.folder), Path(a.db), Path(a.out), use_llm=not a.no_llm, agent=agent)
        print(json.dumps({k: cov[k] for k in ("llm", "missing_required", "rows_by_table", "rejections", "links",
                                              "chunks", "elapsed_s") if k in cov}, indent=2))
        print(f"report: {Path(a.out) / 'coverage.md'}")
    elif a.cmd == "view":
        import uvicorn
        from .viewer.app import create_app
        uvicorn.run(create_app(Path(a.db)), host="127.0.0.1", port=a.port)
    elif a.cmd == "dashboard":
        import uvicorn
        from .web.app import bootstrap, create_dashboard
        bootstrap(Path(a.app_db), Path(a.out))
        uvicorn.run(create_dashboard(Path(a.app_db), Path(a.out)), host="127.0.0.1", port=a.port)
    elif a.cmd == "gold-template":
        from .eval.gold import make_template
        print(make_template(Path(a.out), Path(a.db)))
    elif a.cmd == "score":
        from .eval.gold import score
        print(json.dumps(score(Path(a.gold), Path(a.db), Path(a.out)), indent=2))


if __name__ == "__main__":
    main()
