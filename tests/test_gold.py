import openpyxl
import pytest
from dpr_ingest.eval.gold import COLUMNS, make_template, score
from dpr_ingest.models import DocType, Fact, Method, Source, Verification as V
from dpr_ingest.store import Store


def _db(tmp_path):
    st = Store(tmp_path / "g.db"); st.init_schema()
    def add(key, field, raw, norm, ver, doc=DocType.schedule_b, page=11):
        st.add_fact(Fact(record_type="structure", record_key=key, field=field, value_raw=raw, value_norm=norm,
                         sources=[Source(file_id="f", file_name="Schedule B (NH-753B).pdf", doc_type=doc, page=page)],
                         method=Method.table_parse, verification=ver, extractor_ver="t"))
    add("schedule_b:VUP@130+250", "ch_km", "130+250", 130.25, V.verified)
    add("schedule_b:VUP@130+250", "clearance_m", "5.5", 5.5, V.verified)
    add("schedule_b:VUP@131+300", "clearance_m", "6.5", 6.5, V.needs_check)
    st.build_flat_tables()
    return st


def _gold(path, rows):
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(COLUMNS)
    for r in rows:
        ws.append([r.get(c) for c in COLUMNS])
    wb.save(path)


def test_score_counts(tmp_path):
    st = _db(tmp_path)
    g = tmp_path / "gold.xlsx"
    _gold(g, [
        {"set": "1", "record_key_hint": "schedule_b:VUP@130+250", "field": "clearance_m", "correct_value": "5.5"},
        {"set": "1", "record_key_hint": "schedule_b:VUP@131+300", "field": "clearance_m", "correct_value": "5.5"},
        {"set": "1", "record_key_hint": "schedule_b:VUP@134+560", "field": "clearance_m", "correct_value": "5.5"},
        {"set": "1", "record_key_hint": "schedule_b:VUP@999+999", "field": "clearance_m", "correct_value": None},
    ])
    res = score(g, st.path, tmp_path)
    s = res["overall"]
    assert (s["labelled"], s["correct"], s["wrong"], s["missed"], s["wrong_caught_by_verify"]) == (3, 1, 1, 1, 1)
    assert s["precision"] == pytest.approx(0.5) and s["recall"] == pytest.approx(1 / 3)
    assert (tmp_path / "accuracy.md").exists()


def test_chainage_compared_normalised(tmp_path):
    st = _db(tmp_path)
    g = tmp_path / "gold.xlsx"
    _gold(g, [{"set": "1", "record_key_hint": "schedule_b:VUP@130+250", "field": "ch_km", "correct_value": "130.250"}])
    assert score(g, st.path, tmp_path)["overall"]["correct"] == 1


def test_template_has_four_blank_sets(sample, tmp_path):
    from dpr_ingest.pipeline import run
    db = tmp_path / "t.db"
    run(sample, db, out_dir=tmp_path, use_llm=False)
    path = make_template(tmp_path, db)
    ws = openpyxl.load_workbook(path).active
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    sets = {r[0] for r in rows if r[0]}
    assert sets == {"1 Schedule B structures", "2 TCS schedule PDF", "3 Plan & Profile curves", "4 Cost estimate"}
    ci = COLUMNS.index("correct_value")
    assert all(r[ci] in (None, "") for r in rows)
    assert len(rows) >= 150


def test_absent_marker_counts_false_positives(tmp_path):
    st = _db(tmp_path)
    g = tmp_path / "gold.xlsx"
    _gold(g, [
        # labeller says: this value is not in the source at all, but we extracted one -> wrong
        {"set": "1", "record_key_hint": "schedule_b:VUP@130+250", "field": "clearance_m", "correct_value": "ABSENT"},
        # not in the source and we extracted nothing -> correct
        {"set": "1", "record_key_hint": "schedule_b:VUP@130+250", "field": "skew_deg", "correct_value": "absent"},
        # blank = not labelled yet -> ignored
        {"set": "1", "record_key_hint": "schedule_b:VUP@130+250", "field": "ch_km", "correct_value": None},
    ])
    s = score(g, st.path, tmp_path)["overall"]
    assert (s["labelled"], s["correct"], s["wrong"], s["missed"]) == (2, 1, 1, 0)
