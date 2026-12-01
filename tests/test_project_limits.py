"""The project's chainage range comes from the DPR itself, never from code written for one DPR."""
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import ChainageSystem, DocType, Fact, Method, Source
from dpr_ingest.models import Verification as V
from dpr_ingest.project_limits import choose_limits, limit_facts, package_limits
from dpr_ingest.verify import VerifyContext, verify


def test_limits_read_from_the_dpr(sample):
    facts = []
    for pat in ("*Main Report*.pdf", "PATSC PPT*.pptx", "Schedule B*.pdf"):
        fi = inspect(find(sample, pat))
        fs = limit_facts(fi)
        assert fs, pat
        out = [verify(f, VerifyContext(paths={fi.file_id: fi.path})) for f in fs]
        assert all(f.verification == V.verified for f in out), [(f.field, f.reason) for f in out]
        facts += out
    assert choose_limits(facts) == (116.67, 172.9)


def test_existing_chainage_ranges_are_not_taken():
    from dpr_ingest.project_limits import RANGE
    assert RANGE.search("Design Chainage km 116+670 to km 172+900")
    assert RANGE.search("(Design Ch. 116+670 to Design Ch. 172+900)")
    assert not RANGE.search("from existing Km 202.815 to Km 208.000")
    assert not RANGE.search("Existing Chainage km 118+745 to km 175+100")


def _far_chainage() -> Fact:
    return Fact(record_type="structure", record_key="schedule_b:S#1", field="ch_km", value_raw="300+000",
                value_norm=300.0, sources=[Source(file_id="x", file_name="x.pdf", doc_type=DocType.schedule_b, page=1)],
                method=Method.table_parse, chainage_system=ChainageSystem.design, extractor_ver="t")


def test_no_stated_range_means_no_range_check():
    assert VerifyContext(paths={}).limits is None
    assert verify(_far_chainage(), VerifyContext(paths={})).verification == V.verified
    flagged = verify(_far_chainage(), VerifyContext(paths={}, limits=(116.67, 172.9)))
    assert (flagged.verification, flagged.reason) == (V.needs_check, "out_of_project_limits")


def test_settings_take_the_range_from_the_package(tmp_path):
    from dpr_ingest.rules.appdb import AppDB
    from dpr_ingest.store import Store
    pkg = tmp_path / "pkg.db"
    st = Store(pkg)
    st.init_schema()
    src = Source(file_id="m", file_name="m.pdf", doc_type=DocType.main_report, page=1, bbox=(0, 0, 9, 9))
    for fld, v in (("start_km", 20.5), ("end_km", 61.25)):
        st.add_fact(Fact(record_type="project_limits", record_key="main_report:LIMITS@p1", field=fld,
                         value_raw=str(v), value_norm=v, sources=[src], method=Method.regex,
                         verification=V.verified, extractor_ver="t"))
    st.commit()
    assert package_limits(pkg) == (20.5, 61.25)
    app = AppDB(tmp_path / "app.db")
    pid = app.add_project("Other DPR", tmp_path, pkg)
    assert app.get_settings(pid)["limits_km"] == [20.5, 61.25]
    app.save_setting(pid, "limits_km", [21.0, 60.0], "officer", "checked on the drawings")
    assert app.get_settings(pid)["limits_km"] == [21.0, 60.0]
    none = app.add_project("No range stated", tmp_path, tmp_path / "missing.db")
    assert app.get_settings(none)["limits_km"] is None


def test_road_drawing_without_a_range():
    from dpr_ingest.web.app import road_model
    fs = [{"id": 1, "chainage_km": 30.0, "status": "open", "severity": "Major", "title": "t"},
          {"id": 2, "chainage_km": 45.0, "status": "open", "severity": "Minor", "title": "t"}]
    road = road_model(fs, None, "x")
    assert road["from_label"] and len(road["markers"]) == 2
    assert road_model([], None, "x")["markers"] == []
