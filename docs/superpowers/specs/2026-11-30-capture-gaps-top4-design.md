# Capture gaps, batch 1: data the rules need but part 1 doesn't parse yet

**Date:** 30 Nov 2026. **Asked by the user:** "start with top 4, then the rest one by one".
**Principle (user's):** honesty and high accuracy. Nothing lost silently, nothing trusted unchecked; every finding green/orange/red with a reason.

## 1. BOQ quantity ↔ measurement sheets (cost estimate)

**Found:** abstract quantities are formulas pointing to measurement totals, e.g. `Abs-MCW(Wid)!B6 = 'Mes-MCW(Wid)'!I14`. The abstract description points to the item's header row (`E6 = 'Mes-MCW(Wid)'!B8`). Measurement totals are `SUM` of lines, and lines are `PRODUCT(Nos, L, W, D)`. There are 1,369 formula cells in abstracts.

**Build:** a new record `qty_trace` per abstract item, read from the workbook twice (formulas and cached values).
Fields:
- `qty` (cell)
- `qty_formula` (formula text; verified against the formula workbook, method `excel_cell`)
- `typed_in` (1 if the quantity is a typed number, not a formula)
- `ref_sheet`, `ref_cell`, `ref_value`
- `in_item_block`: 1 if the referenced total row lies between the item's header row and the next item's header row
- `qty_diff` = |qty − ref_value|
- `lines_sum`, `sum_diff`: Σ of the line cells the total sums, against the total

The derived fields cite their input cells.

**Rules** (threshold, no new check type):
| Rule | Check | Severity |
|---|---|---|
| BOQ-QTY-WRONG-ITEM | `in_item_block` ≥ 1 | Critical |
| BOQ-QTY-TYPED | `typed_in` ≤ 0 | Advisory |
| BOQ-QTY-MISMATCH | `qty_diff` ≤ 1 | Major |
| BOQ-MES-SUM | `sum_diff` ≤ 1 | Major |

## 2. Schedule D deviations + printed totals (built before 3, which needs it)

- **Deviation list:** Schedule D's "Deviations from the Manual" tables become record `deviation` (sr, clause, item, description).
- **Deviation-aware rules:** a rule can set `deviation_keywords`. If a deviation row's item or description matches one, the finding is kept but marked **"Declared deviation (Schedule D Sr n)"**, its severity becomes **Advisory**, and the deviation row is cited as evidence. Undeclared non-compliance keeps its severity.
- **Printed totals:** a PDF table row whose first text cell starts with "Total" becomes record `table_total` (table_id, column label, printed value), plus derived `computed_sum` of the same column's numbers in that table and `diff`. Rule PDF-TOTAL: `diff` ≤ 0.5, Minor. NH-753B: Schedule D 24,760 vs 24,756.

## 3. Extra width on curves (curve report)

- Parse the "Widening" reference table (two-lane row by radius band) into record `widening_ref`.
- Rule GEO-WIDEN-TABLE: the reference values ≥ SP:84 Table 2.5 (75–100 m → 0.9 m, 101–300 m → 0.6 m).
- Rule GEO-EXTRA-WIDTH: every curve with R ≤ 300 m lies in a listed section of kind `widening`. None exist in this DPR, so each curve is flagged as an **orange Advisory**: "SP:84 Table 2.5 requires 0.6 m extra width; no curve-specific provision found in TCS schedule, TCS drawings or curve report; confirm it is provided."

## 4. TCS drawing widths

- Per TCS drawing page: the TCS code, plus component labels (CARRIAGEWAY, PAVED SHOULDER, EARTHEN SHOULDER, MEDIAN, SHY) each paired with the nearest dimension number (mm) in its column.
- Record `tcs_section`: `carriageway_mm`, `paved_shoulder_mm`, `earthen_shoulder_mm`, `median_mm`.
- The pairing is by position, so rules cap confidence at orange: "dimension read by its position next to the label".
- **Rules:**
  - TCS-CW: carriageway ≥ 7000 mm (2 × 3.5 m, SP:84 2.4).
  - TCS-PS: paved shoulder ≥ 2500 mm (SP:84 Table 2.3, open country), with `deviation_keywords: [shoulder]`.
  - TCS-MED: median ≥ 5000 mm raised (Table 2.2), Advisory.

## Not in this batch

Traffic, pavement and road furniture (they need IRC:37, IRC:64 and SP:84 §9 researched), Schedule C facilities, Schedule A utilities and built-up stretches, Main Report design standards, picture pages, the full complete-capture layer.
