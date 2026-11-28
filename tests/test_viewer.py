import pytest
from conftest import find
from fastapi.testclient import TestClient
from dpr_ingest.inventory import inspect
from dpr_ingest.parsers.excel_cost import parse_cost_estimate
from dpr_ingest.parsers.pdf_drawings import parse_plan_profile
from dpr_ingest.parsers.pdf_tables import parse_schedule_structures
from dpr_ingest.store import Store
from dpr_ingest.viewer.app import create_app


@pytest.fixture(scope="module")
def client(sample, tmp_path_factory):
    db = tmp_path_factory.mktemp("v") / "v.db"
    st = Store(db); st.init_schema()
    for pattern, fn in (("Schedule B*.pdf", parse_schedule_structures), ("Cost Estimate*.xlsx", parse_cost_estimate),
                        ("NH 753B - Plan & Profile.pdf", parse_plan_profile)):
        fi = inspect(find(sample, pattern))
        st.add_file(fi.file_id, fi.path, fi.name, fi.doc_type.value, fi.sha256, fi.pages, 0)
        st.add_facts(fn(fi))
    st.build_flat_tables()
    return TestClient(create_app(db)), st


def fid(st, key, field):
    return st.query("SELECT id FROM facts WHERE record_key=? AND field=?", (key, field))[0]["id"]


def test_render_pdf_highlight(client):
    c, st = client
    i = fid(st, "schedule_b:VUP@130+250", "ch_km")
    src = st.sources(i)[0]
    r = c.get("/render", params={"source_id": src["id"]})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and len(r.content) > 10_000


def test_render_rotated_drawing(client):
    c, st = client
    src = st.sources(fid(st, "plan_profile:HIP@120+927.84", "radius_m"))[0]
    r = c.get("/render", params={"source_id": src["id"]})
    assert r.status_code == 200 and len(r.content) > 10_000


def test_fact_page_excel(client):
    c, st = client
    r = c.get(f"/fact/{fid(st, 'cost:TCS#1', 'from_km')}")
    assert r.status_code == 200 and "B7" in r.text and "136100" in r.text and "TCS Schedule" in r.text


def test_table_browser_links_to_facts(client):
    c, _ = client
    r = c.get("/table/structures")
    assert r.status_code == 200 and "/fact/" in r.text and "130+250" in r.text


def test_compare(client):
    c, st = client
    a, b = fid(st, "schedule_b:VUP@130+250", "ch_km"), fid(st, "cost:TCS#1", "from_km")
    r = c.get("/compare", params={"a": a, "b": b})
    assert r.status_code == 200 and r.text.count("<section") == 2


def test_render_rejects_huge_dpi_and_pad(client):
    c, st = client
    src = st.sources(fid(st, "schedule_b:VUP@130+250", "ch_km"))[0]
    assert c.get("/render", params={"source_id": src["id"], "dpi": 5000}).status_code == 422
    assert c.get("/render", params={"source_id": src["id"], "pad": 1e6}).status_code == 422
