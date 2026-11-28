from dpr_ingest.models import Fact, Source, DocType, Method, Verification, ChainageSystem, Chunk
from dpr_ingest.store import Store


def src(page=11, bbox=(84.7, 285.8, 127.5, 299.0)):
    return Source(file_id="f1", file_name="Schedule B.pdf", doc_type=DocType.schedule_b, page=page, bbox=bbox)


def fact(field, raw, norm, ver=Verification.verified, sources=None):
    return Fact(record_type="structure", record_key="schedule_b:VUP@130+250", field=field, value_raw=raw,
                value_norm=norm, sources=sources or [src()], method=Method.table_parse,
                verification=ver, chainage_system=ChainageSystem.design if field == "ch_km" else None,
                extractor_ver="t")


def test_add_and_read_fact(tmp_path):
    st = Store(tmp_path / "x.db"); st.init_schema()
    fid = st.add_fact(fact("ch_km", "130+250", 130.25, sources=[src(), src(page=12, bbox=(1, 2, 3, 4))]))
    rows = st.sources(fid)
    assert len(rows) == 2
    assert (rows[0]["x0"], rows[0]["y0"], rows[0]["x1"], rows[0]["y1"]) == (84.7, 285.8, 127.5, 299.0)
    assert rows[1]["page"] == 12
    got = st.facts("structure")[0]
    assert got["value_norm"] == 130.25 and got["doc_type"] == "schedule_b"


def test_flat_structures(tmp_path):
    st = Store(tmp_path / "x.db"); st.init_schema()
    st.add_fact(fact("structure_type", "VUP", "VUP"))
    st.add_fact(fact("ch_km", "130+250", 130.25))
    st.add_fact(fact("total_span_m", "1 x 20", 20.0))
    st.add_fact(fact("clearance_m", "5.5", 5.5, ver=Verification.needs_check))
    st.build_flat_tables()
    rows = st.query("SELECT * FROM structures")
    assert len(rows) == 1
    r = rows[0]
    assert (r["type"], r["ch_km"], r["total_span_m"], r["clearance_m"]) == ("VUP", 130.25, 20.0, 5.5)
    assert r["min_verification"] == "needs_check"
    assert r["record_key"] == "schedule_b:VUP@130+250"


def test_fts_search(tmp_path):
    st = Store(tmp_path / "x.db"); st.init_schema()
    st.add_chunk(Chunk(file_id="f1", page=11, text="VUP at 130+250 with 1 x 20 span", chainages=[130.25]))
    st.add_chunk(Chunk(file_id="f1", page=12, text="Minor bridge", chainages=[]))
    hits = st.search('"130+250"')
    assert [h["page"] for h in hits] == [11]
