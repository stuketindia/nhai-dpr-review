import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.parsers.excel_cost import parse_cost_estimate


@pytest.fixture(scope="module")
def ce(sample):
    fi = inspect(find(sample, "Cost Estimate*.xlsx"))
    return fi, parse_cost_estimate(fi)


def by(facts, key):
    return {f.field: f for f in facts if f.record_key == key}


def test_tcs_sheet_first_row(ce):
    t = by(ce[1], "cost:TCS#1")
    assert t["from_km"].value_norm == 136.1 and t["to_km"].value_norm == 138.1
    assert t["length_m"].value_norm == 2000 and t["tcs_code"].value_raw == "TCS-1"
    assert [t[k].sources[0].cell for k in ("from_km", "to_km", "length_m", "tcs_code")] == ["B7", "C7", "D7", "E7"]
    assert t["from_km"].record_type == "tcs_segment"


def test_abs_first_item(ce):
    i1 = by(ce[1], "cost:Abs-MCW(Wid)#1")
    assert i1["rate"].value_norm == 41599 and i1["unit"].value_raw == "Hectare"
    assert i1["morth_ref"].value_raw == "2.3 (ii) A" and i1["amount"].value_norm == 0
    assert "qty" not in by(ce[1], "cost:Abs-MCW(Wid)#2")  # B7 is empty: absence is not zero


def test_item_ref_subrow_attaches(ce):
    i2 = by(ce[1], "cost:Abs-MCW(Wid)#2")
    assert i2["item_ref"].value_raw == "Item No. 3.3" and i2["item_ref"].sources[0].cell == "E8"


def test_repeated_serials_do_not_merge(ce):
    keys = [f.record_key for f in ce[1] if f.record_type == "boq_item" and f.field == "description"]
    assert len(keys) == len(set(keys))
    assert not [f for f in ce[1] if f.record_key.startswith("cost:TCS#") and f.field == "from_km" and f.value_norm is None]


def test_column_layout_varies_by_sheet(ce):
    # Abs-Toll has no Reference column: description is column D, amount column G
    toll = [f for f in ce[1] if f.record_key == "cost:Abs-Toll#1"]
    fields = {f.field: f.sources[0].cell[0] for f in toll}
    assert fields.get("description") == "D" and fields.get("amount") == "G" and "morth_ref" not in fields


def test_recap_total(ce):
    t = by(ce[1], "cost:RECAP (HAM)#total_civil")
    assert t["amount_inr"].value_norm == pytest.approx(7900795909.5087, rel=1e-12)
    assert t["amount_inr"].sources[0].cell == "C21"
    assert by(ce[1], "cost:RECAP (EPC)#1")["amount_inr"].value_norm == 2356525539


def test_all_cost_facts_verify(ce):
    from collections import Counter
    from dpr_ingest.verify import verify, VerifyContext
    fi, facts = ce
    ctx = VerifyContext(paths={fi.file_id: fi.path})
    res = Counter((v.verification.value, v.reason) for v in (verify(f, ctx) for f in facts))
    assert not [k for k in res if k[0] == "failed"], res
    assert len({f.record_key for f in facts if f.record_type == "boq_item"}) >= 100


def test_column_number_row_is_not_an_item(ce):
    # several abstract sheets have a row '1 2 3 4 5 6 7' under the header (column numbers)
    for f in ce[1]:
        if f.record_type == "boq_item" and f.record_key.endswith("#1") and f.field == "qty":
            row = {g.field: g.value_norm for g in ce[1] if g.record_key == f.record_key}
            assert not (row.get("qty") == 2 and row.get("rate") in (5, 6)), f.record_key
