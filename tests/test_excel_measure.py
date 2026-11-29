from collections import Counter

import pytest
from conftest import find
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers.excel_measure import parse_qty_traces
from dpr_ingest.verify import VerifyContext, verify


@pytest.fixture(scope="module")
def tr(sample):
    fi = inspect(find(sample, "Cost Estimate*.xlsx"))
    return fi, parse_qty_traces(fi)


def rec(facts, key):
    return {f.field: f for f in facts if f.record_key == key}


def test_first_item_traced_to_its_measurement(tr):
    r = rec(tr[1], "cost:Abs-MCW(Wid)#1")
    assert r["qty_formula"].value_raw == "='Mes-MCW(Wid)'!I14"
    assert r["ref_sheet"].value_norm == "Mes-MCW(Wid)" and r["ref_cell"].value_norm == "I14"
    assert r["item_header_row"].value_norm == 8 and r["in_item_block"].value_norm == 1
    assert r["typed_in"].value_norm == 0 and r["qty_diff"].value_norm == 0
    assert r["ref_value"].sources[0].sheet == "Mes-MCW(Wid)" and r["ref_value"].sources[0].cell == "I14"


def test_many_items_traced(tr):
    keys = {f.record_key for f in tr[1]}
    assert len(keys) >= 150
    assert not [k for k, n in Counter((f.record_key, f.field) for f in tr[1]).items() if n > 1]


def test_trace_facts_verify(tr):
    fi, facts = tr
    from dpr_ingest.pipeline import verify_all
    out = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    bad = [(f.record_key, f.field, f.value_raw, f.reason) for f in out if f.verification == V.failed]
    assert not bad, bad[:5]


def test_block_uses_sheet_order_not_abstract_order(tr):
    # Mes-Furniture lists item 14 (row 153) before item 13 (row 161): both quantities are in their own blocks
    for k in ("cost:Abs-Furniture#13", "cost:Abs-Furniture#14"):
        assert rec(tr[1], k)["in_item_block"].value_norm == 1, k


def test_column_number_row_not_traced(tr):
    for k in ("cost:ABS Light#1", "cost:ABS Retaining.#1", "cost:ABS. OF FURNITURE#1"):
        r = rec(tr[1], k)
        assert not (r.get("qty") and r["qty"].value_norm == 2 and r["typed_in"].value_norm == 1), k


def test_real_counts_pinned(tr):
    """Spot-checked 30 Nov: 4 typed-in quantities, all in the toll-plaza abstract (e.g. 82.72); none taken
    from another item. Only simple '=SUM(col a:col b)' totals are re-added (6 on this file)."""
    typed = sorted(f.record_key for f in tr[1] if f.field == "typed_in" and f.value_norm == 1)
    assert len(typed) == 4 and all(k.startswith("cost:Abs-Toll#") for k in typed)
    assert not [f for f in tr[1] if f.field == "in_item_block" and f.value_norm == 0]


def test_sum_range_is_capped():
    import time
    import openpyxl
    from dpr_ingest.parsers.excel_measure import sum_lines
    ws = openpyxl.Workbook().active
    for r in range(10, 13):
        ws[f"I{r}"] = 2.0
    assert sum_lines(ws, "I", 10, 12) == 6.0
    t = time.time()
    assert sum_lines(ws, "I", 1, 1048576) is None  # absurd range from a hostile file: skipped, not iterated
    assert sum_lines(ws, "I", 12, 10) is None
    assert time.time() - t < 1
