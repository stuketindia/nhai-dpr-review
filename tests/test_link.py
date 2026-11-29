from dpr_ingest.link import link_all
from dpr_ingest.models import ChainageSystem, DocType, Fact, Method, Source, Verification
from dpr_ingest.store import Store


def add(st, doc, key, rtype, **fields):
    for fld, val in fields.items():
        st.add_fact(Fact(record_type=rtype, record_key=key, field=fld, value_raw=str(val), value_norm=val,
                         sources=[Source(file_id=doc, file_name=doc, doc_type=DocType(doc), page=1)],
                         method=Method.table_parse, verification=Verification.verified,
                         chainage_system=ChainageSystem.design if fld.endswith("_km") else None, extractor_ver="t"))


def make(tmp_path):
    st = Store(tmp_path / "l.db"); st.init_schema(); return st


def test_structures_link_within_tolerance(tmp_path):
    st = make(tmp_path)
    add(st, "schedule_b", "schedule_b:VUP@130+250", "structure", structure_type="VUP", ch_km=130.25)
    add(st, "schedule_a", "schedule_a:VUP@130+245", "structure", structure_type="VUP", ch_km=130.245)
    add(st, "schedule_a", "schedule_a:PUP@130+250", "structure", structure_type="PUP", ch_km=130.25)
    st.build_flat_tables()
    n_before = st.query("SELECT COUNT(*) n FROM facts")[0]["n"]
    link_all(st)
    links = st.query("SELECT * FROM links WHERE record_type='structure'")
    assert len(links) == 1
    l = links[0]
    assert {l["key_a"], l["key_b"]} == {"schedule_b:VUP@130+250", "schedule_a:VUP@130+245"}
    assert abs(l["delta_km"] - 0.005) < 1e-9 and 0.89 < l["score"] <= 0.9
    assert st.query("SELECT COUNT(*) n FROM facts")[0]["n"] == n_before


def test_existing_chainage_not_linked_by_distance(tmp_path):
    st = make(tmp_path)
    add(st, "schedule_b", "schedule_b:MJB@162+840", "structure", structure_type="MJB", ch_km=162.84)
    st.add_fact(Fact(record_type="structure", record_key="schedule_a:MJB@162+840", field="ch_km", value_raw="162+840",
                     value_norm=162.84, sources=[Source(file_id="a", file_name="a", doc_type=DocType.schedule_a)],
                     method=Method.table_parse, chainage_system=ChainageSystem.existing, extractor_ver="t"))
    add(st, "schedule_a", "schedule_a:MJB@162+840", "structure", structure_type="MJB")
    st.build_flat_tables()
    link_all(st)
    assert st.query("SELECT COUNT(*) n FROM links")[0]["n"] == 0


def test_tcs_overlap_and_curves(tmp_path):
    st = make(tmp_path)
    add(st, "tcs_schedule", "tcs_pdf:TCS#1", "tcs_segment", from_km=116.67, to_km=117.24, tcs_code="TCS-1")
    add(st, "cost_estimate", "cost:TCS#9", "tcs_segment", from_km=116.70, to_km=117.30, tcs_code="TCS-1")
    add(st, "cost_estimate", "cost:TCS#10", "tcs_segment", from_km=117.30, to_km=118.0, tcs_code="TCS-2")
    add(st, "curve_report", "curve_report:HC#14", "h_curve", start_km=120.768, end_km=121.088, radius_m=360.0)
    add(st, "plan_profile", "plan_profile:HIP@120+927.84", "h_curve", hip_km=120.928, radius_m=360.0)
    st.build_flat_tables()
    link_all(st)
    t = st.query("SELECT * FROM links WHERE record_type='tcs_segment'")
    assert len(t) == 1 and {t[0]["key_a"], t[0]["key_b"]} == {"tcs_pdf:TCS#1", "cost:TCS#9"}
    h = st.query("SELECT * FROM links WHERE record_type='h_curve'")
    assert len(h) == 1


def test_unparseable_chainage_does_not_crash_linking(tmp_path):
    st = make(tmp_path)
    add(st, "schedule_b", "schedule_b:VUP@130+250", "structure", structure_type="VUP", ch_km=130.25)
    st.add_fact(Fact(record_type="structure", record_key="schedule_a:VUP@12,450", field="ch_km", value_raw="12,450",
                     value_norm=None, sources=[Source(file_id="a", file_name="a", doc_type=DocType.schedule_a, page=1)],
                     method=Method.table_parse, verification=Verification.needs_check, extractor_ver="t"))
    add(st, "schedule_a", "schedule_a:VUP@12,450", "structure", structure_type="VUP")
    st.build_flat_tables()
    assert st.query("SELECT ch_km FROM structures WHERE record_key='schedule_a:VUP@12,450'")[0]["ch_km"] is None
    link_all(st)


def test_generic_culvert_links_to_specific_culvert_types(tmp_path):
    st = make(tmp_path)
    add(st, "schedule_b", "schedule_b:CULVERT@117+960", "structure", structure_type="CULVERT", ch_km=117.96)
    add(st, "plan_profile", "plan_profile:BOX_CULVERT@117+960", "structure", structure_type="BOX_CULVERT", ch_km=117.96)
    add(st, "plan_profile", "plan_profile:MNB@117+960", "structure", structure_type="MNB", ch_km=117.96)
    st.build_flat_tables()
    link_all(st)
    links = st.query("SELECT key_a, key_b, reason FROM links WHERE record_type='structure'")
    assert len(links) == 1 and "BOX_CULVERT" in links[0]["key_a"] + links[0]["key_b"]
