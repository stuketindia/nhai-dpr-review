"""Run every catalogue rule on a built package DB and print each check's result, plus the findings of chosen rules.

  uv run python tools/outcomes.py                       # all outcomes
  uv run python tools/outcomes.py LAND-MR CLR-EC        # ... and the findings of these rules

Uses a throwaway app DB in a temp folder; out/nh753b.db must be built first
(uv run python -m dpr_ingest run data/extracted --db out/nh753b.db)."""
import sys
import tempfile
from collections import Counter
from pathlib import Path

from dpr_ingest.rules.appdb import AppDB
from dpr_ingest.rules.engine import findings, outcomes, run_rules
from dpr_ingest.rules.model import load_catalogue

pkg = Path("out/nh753b.db")
tmp = Path(tempfile.mkdtemp())
app = AppDB(tmp / "o.db")
app.seed_rules(load_catalogue())
pid = app.add_project("check", Path("out"), pkg)
rid = run_rules(app, pid, "tools/outcomes.py")
outs = outcomes(app, rid)
for o in outs:
    print(f"{o['confidence']:6} {o['status']:16} {o['rule_id']:18} checked={o['checked']} skipped={o['skipped']} "
          f"findings={o['findings']} | {o['reason'][:200]}")
print(len(outs), "checks:", dict(Counter(o["confidence"] for o in outs)))
wanted = set(sys.argv[1:])
for f in findings(app, rid):
    if f["rule_id"] in wanted:
        print(" -", f["rule_id"], f.get("confidence"), f["message"])
