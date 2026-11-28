import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.parsers.other import kmz_points, pptx_chunks
from dpr_ingest.parsers.pdf_text import chunks


def test_chunks_have_chainages(sample):
    fi = inspect(find(sample, "Schedule B*.pdf"))
    p11 = [c for c in chunks(fi) if c.page == 11]
    assert any(130.25 in c.chainages for c in p11)
    assert all(len(c.text) <= 1200 for c in p11)


def test_repeated_page_header_stripped(sample):
    fi = inspect(find(sample, "Schedule B*.pdf"))
    assert not [c for c in chunks(fi) if c.text.strip() == "National Highways Authority of India"]


def test_pptx_and_kmz(sample):
    p = list(pptx_chunks(inspect(find(sample, "*.pptx"))))
    assert p and all(c.page for c in p)  # page = slide number
    pts = kmz_points(inspect(find(sample, "*.kmz")))
    assert len(pts) > 100 and all(-180 <= lon <= 180 and -90 <= lat <= 90 for lon, lat in pts)
