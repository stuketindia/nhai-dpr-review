"""AGENTS.md rule 1: nothing specific to one DPR in src/. The sample package's place names, highway number, chainages
and consultant must not appear in the code or its vocabularies. Only the default output file name 'nh753b.db' is
allowed: it names a file, it is not data the checks use."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
FORBIDDEN = re.compile(r"netrang|sagbara|dediapada|gdrpl|\b(?:nh[\s-]*)?753\s*b\b|116\s*\+\s*670|172\s*\+\s*9\d\d"
                       r"|\b116\.67\b|\b172\.9\b", re.I)
ALLOWED = re.compile(r"nh753b\.db", re.I)


def test_no_sample_dpr_values_in_the_source():
    hits = []
    for f in sorted(SRC.rglob("*")):
        if f.suffix not in (".py", ".yaml", ".html", ".js", ".css") or "__pycache__" in f.parts:
            continue
        for n, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
            if FORBIDDEN.search(ALLOWED.sub("", line)):
                hits.append(f"{f.relative_to(SRC)}:{n}: {line.strip()[:100]}")
    assert hits == [], "\n".join(hits)
