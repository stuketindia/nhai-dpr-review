from dpr_ingest.inventory import scan, classify
from dpr_ingest.models import DocType


def test_classify_names():
    assert classify("Schedule B (NH-753B).pdf", "") == DocType.schedule_b
    assert classify("TCS Schedule NH-753B (02-09-2026).pdf", "") == DocType.tcs_schedule
    assert classify("NH 753B TCS -02-09-2026.pdf", "") == DocType.tcs_drawing
    assert classify("random.pdf", "") == DocType.unknown


def test_scan_sample(sample):
    files = {f.name: f for f in scan(sample)}
    assert len(files) == 15
    b = files["Schedule B (NH-753B).pdf"]
    assert b.pages == 61 and b.scanned_pages == [] and b.doc_type == DocType.schedule_b
    assert files["NH 753B - Pavement Design Report.pdf"].scanned_pages == [7, 10, 11, 13, 14, 25, 26, 127]
    assert 70 in files["NH 753B Draft DPR (Main Report)-R1.pdf"].scanned_pages  # pasted TCS drawing
    assert "HCR Data " in files["Curve Reports NH-753B.xlsx"].sheets
    assert not [f.name for f in files.values() if f.doc_type == DocType.unknown]
    assert len({f.file_id for f in files.values()}) == 15
