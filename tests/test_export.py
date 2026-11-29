import io

import docx
import openpyxl
import pytest
from dpr_ingest.rules.engine import findings, run_rules
from dpr_ingest.rules.export import letter_docx, register_xlsx
from dpr_ingest.rules.review import decide


@pytest.fixture
def reviewed(app_with_project):
    app, pid = app_with_project
    run_rules(app, pid, "test")
    fs = [f for f in findings(app, project_id=pid) if f["rule_id"] == "GEO-R-ABS"]
    decide(app, pid, fs[0]["fingerprint"], "accepted", officer="S. Agrawal", note="check radius",
           evidence_hash=fs[0]["evidence_hash"])
    decide(app, pid, fs[1]["fingerprint"], "edited", officer="S. Agrawal", edited_title="Radius 230 m at HIP 139+865",
           evidence_hash=fs[1]["evidence_hash"])
    decide(app, pid, fs[2]["fingerprint"], "rejected", officer="S. Agrawal", note="listed exception",
           evidence_hash=fs[2]["evidence_hash"])
    return app, pid, fs


def test_letter_has_only_accepted_and_edited(reviewed):
    app, pid, fs = reviewed
    d = docx.Document(io.BytesIO(letter_docx(app, pid, officer="S. Agrawal")))
    text = "\n".join(p.text for p in d.paragraphs)
    assert text.count("Obs. ") == 2
    assert "Radius 230 m at HIP 139+865" in text  # edited title used
    assert "listed exception" not in text  # rejected finding absent
    assert "p." in text or "!" in text  # source references
    assert "machine-assisted" in text.lower() and "IRC:SP:84-2019" in text


def test_register_lists_all_with_status(reviewed):
    app, pid, fs = reviewed
    ws = openpyxl.load_workbook(io.BytesIO(register_xlsx(app, pid))).active
    rows = list(ws.iter_rows(values_only=True))
    header = rows[0]
    assert "Status" in header and "References" in header
    statuses = [r[header.index("Status")] for r in rows[1:]]
    assert len(rows) - 1 == len(findings(app, project_id=pid))
    assert {"accepted", "edited", "rejected", "open"} <= set(statuses)


def test_register_neutralises_formulas(reviewed):
    app, pid, fs = reviewed
    decide(app, pid, fs[3]["fingerprint"], "accepted", officer="=cmd|' /C calc'!A0",
           note='=HYPERLINK("http://evil","x")', evidence_hash=fs[3]["evidence_hash"])
    ws = openpyxl.load_workbook(io.BytesIO(register_xlsx(app, pid))).active
    for row in ws.iter_rows(min_row=2):
        for c in row:
            assert c.data_type != "f", c.value
            if isinstance(c.value, str):
                assert not c.value.startswith(("=", "+", "-", "@", "\t", "\r")), c.value
