# Batch 5: Cost estimate, centages and pre-construction costs

**Branch:** `codex/batch-5-cost`. **Checklist items:** S4, S11, S13, S15, P2, P8, Q4, N10, F5, T3 (10).
Read `docs/codex/README.md` first. **(seen)** means checked by eye on the NH-753B files.

## Background: what exists already

- `cost_lines` records hold the cost abstract from the Main Report (pp. 51–52, in rupees) and the PATSC deck (slides 25–27, in crore). Parser: `parsers/summary.py` `parse_cost_lines`.
- The rules `COST-ABSTRACT` (each line equals its own label) and `COST-MR-PATSC` (Main Report vs deck) work. Copy their design.
- The workbook (`Cost Estimate - Road works (R4) (15.09.2026).xlsx`, 77 sheets) is parsed for the BOQ, measurements and the TCS schedule (`parsers/excel_*.py`). Its abstract is **not** parsed yet.

## S13: abstract in the deck and Main Report equals the cost estimate workbook

- **Parse** the workbook's recapitulation sheet into `cost_line` records with `doc_type` `cost_estimate`, reusing `HEADS`, `_ref`, `cost_expectation` from `summary.py`. Factor out what you need; don't duplicate it.
  - Find the sheet by the words in its header ("RECAPULATION"/"RECAPITULATION", "Abstract of Cost", "Total Civil Cost"), not by its name.
  - The amount column is found by its header ("Amount (Rs. Cr.)" or "Amount (Rs.)" with the unit read from the header).
  - Ignore "Old Amount" and "Diff" columns: take the first amount column whose header has no "old"/"diff"/"previous".
- **NH-753B (seen):** the sheet is 'RECAP (HAM)'. Sub-estimates 1–17, "Total Civil Cost: 790.0795909 Cr", "Labour Cess @ 1% 7.9008", "Utility Shifting Excl GST 42.3729", "(A) 840.3533", "i GST @ 18% 151.2636", "(B) 991.6169", ii 8.4035, iii 8.2958, iv 56.0245, "(C) 1064.3408", v 8.4035, vi 42.0177, vii 8.4035, viii 24.7904, "(D) 83.6152", ix 35.1254, x 52.6927, xi 16.8071, "(E) 104.6251", "Total Project Cost (B+C+D+E) 1252.581".
  - There is also an upper block where i, (B), ii, (C), (D) are 0 or a different set ("Escalation @ 5% for 4 years on (B): 0"). Those zero rows belong to an older layout. Take the block that ends in "Total Project Cost". If both blocks carry the same ref, keep the one under "Labour Cess"/"(A)"; document the rule you chose in the spec.
- **Rules:**
  - `COST-MR-WORKBOOK` and `COST-PATSC-WORKBOOK` (match, Major, tolerance 0.006 Cr), same as `COST-MR-PATSC`.
  - `COST-ABSTRACT` automatically covers the workbook lines too, once `TABLE_DOCS["cost_lines"]` includes `cost_estimate`.
- **Expect:**
  - The workbook equals the deck: grade separated structures 66.7749 vs deck 66.77; bus bay 0.9011 vs 0.90; total civil 790.08.
  - The Main Report differs from both (66.96, 0.788, 790.15). This shows the **Main Report is the outdated one**. Say that in the PR.
  - `COST-ABSTRACT` on the workbook flags iii (8.2958 vs the label's 8.824) and (C) (1064.34 vs the label's A+ii+iii+iv = 913.08), the same errors as the other two documents.

## S11: centages: computed on the right base, and rates stated

- **What you can check without the rate circulars:**
  - (a) each centage line states its rate and base (this is mostly done by `COST-ABSTRACT`);
  - (b) the same rate is used in all three documents, so parse `rate_pct` and `base` into `cost_line` and add rule `COST-RATE-MATCH`;
  - (c) **Labour cess = 1 % of the cost of construction.** Building and Other Construction Workers' Welfare Cess Act 1996, s. 3: "at such rate not exceeding two per cent, but not less than one per cent". Quote it only if you can find the Act's text; otherwise write the rule with `enabled: false`.
  - (d) GST: only check that the rate stated is the one applied (`COST-ABSTRACT` does this).
- **Rates in force** (contingency, supervision, escalation, O&M, IC & pre-operative, financing, IDC) come from MoRTH/NHAI circulars, which are **not** in `references/`. Do not hard-code them. Instead, keep `COST-RATES` manual, and change its `what` text to list the rates the DPR uses (render them from the parsed `rate_pct` values in the outcome reason if feasible; otherwise leave it as text).
- **Normative cost:** the workbook's 'Normative' sheet and deck slide 35 **(seen)**: "lump-sum provision @ 10% to 15% of Total Project Cost … Normative Cost has been considered 10%". Parse a normative row's stated range and adopted percent into a record; rule `COST-NORMATIVE-RANGE`: the adopted % is inside the stated range. The range is the DPR's own; quote it as such.

## S15: escalation stated (RFP S2-13.2)

- **Rule `COST-ESCALATION`:** the abstract has an escalation line with a rate (presence on `cost_lines` with "escalation" in the label).
- **Observation for the PR (seen):** the workbook carries two different escalation statements: "Escalation @ 5% for 4 years on (B): 0" and "vi Price Escalation @ 2.5% p.a. on (A): 42.0177". Add rule `COST-ESCALATION-ONE` (Minor): more than one non-zero escalation rate in a document is a finding. A zero-valued old line is not a finding, but mention it.

## P8, Q4, N10: land, utility and environment costs in the project cost

- **Rules** (presence on `cost_lines`, Major):
  - `COST-HAS-LA` (land acquisition)
  - `COST-HAS-UTILITY` (utility shifting)
  - `COST-HAS-ENV` (environmental mitigation and/or compensatory afforestation)

  Each is a line with that head and an amount > 0, in the Main Report and in the deck. Add heads to `HEADS` with standard words.
- **Supporting sheets vs abstract (seen):**
  - 'Forest-LA': forest clearance and compensatory afforestation grand total 351,253,980 Rs = 35.1254 Cr, which equals abstract ix ✓. Land acquisition total 526,926,550 Rs = 52.6927 Cr, which equals abstract x ✓.
  - 'UTILITY': "Shifting Cost of All Utilities … Say: 100000000" = **10.00 Cr**, but the abstract's "Utility Shifting Excl GST" = **42.37 Cr** (= 50 Cr / 1.18; the cell next to it says "A2 500000000"). The abstract does not use the utility sub-estimate: a real finding.
  - Rule `COST-SUBEST-MATCH` (match, Major): a sub-estimate sheet's total equals the abstract line with the same head. Find sub-estimate sheets by their title words ("Cost of Utility Shifting", "Cost for Land Acquisition", "Forest Clearance"), and their total by "Total"/"Grand Total"/"Say".
- **Land and forest areas inside 'Forest-LA' (seen):**
  - Reserved Forest 62.76 ha + Protected Forest 43.6806 ha = 106.4406 ha priced. The Main Report (pp. 40–43) and deck slide 14 say 45.2631 ha reserved + 35.3848 ha protected = 80.6479 ha to be diverted.
  - The LA sheet prices "Pvt 68.222 ha". That is the Main Report's Table 6-2 figure, while its land table says 70.0778.
  - Emit `land_area` records (kind `forest_reserved`, `forest_protected`, `private`) from this sheet with `doc_type` `cost_estimate`, so the existing `land` links and new rules `LAND-WORKBOOK-MR` (match, orange cap as for `LAND-MR-PATSC`) pick them up. Add the two forest sub-kinds to `parsers/project_facts.py` `LAND_KINDS` and parse the Main Report's reserved/protected diversion areas too ("approximately 45.2631 Ha of reserved forest land needs to be diverted"). Use new kinds so they are not confused with "forest land to acquire".

## P2: land table arithmetic in the deck (PPTX table totals)

- Extend `parse_table_totals` (or write `parse_pptx_table_totals`) to PPTX tables: a row or column labelled Total equals the sum of the others. Emit the same `table_total` records so `PDF-TOTAL` covers them (rename its title to "Printed total does not match …" and keep the id).
- **NH-753B (seen):** deck slide 12: 222.5498 + 69.4077 = 291.9575 ✓; 122.6518 + 62.9541 + 70.0826 + 36.2690 = 291.9575 ✓; so green. The traffic table on slide 8 also sums ✓.
- **Careful:** in the land table, "Total Land Required" is the **first** row, not the last. Detect the total by its label, not by position.

## S4: BOQ gives cement, steel and bitumen quantities (Works Manual (r))

- Quote WM (r) from `references/nhai/works_manual.txt`.
- Search every workbook sheet for a material-quantity statement: rows naming cement / steel (reinforcement, HYSD) / bitumen with a quantity and unit (MT, tonne, bags). Record `material_qty` (material, qty, unit, sheet/cell).
- **Rule `BOQ-MATERIALS`** (`required_item`-like presence, Major): each of the three must be stated. If batch 3's `required_item` check type is merged, reuse it; otherwise implement as presence over a summary record.
- **NH-753B:** unknown. Search the sheets ('Summary Str.', 'Sheet1', 'Abs-*') and report what you find.

## F5: junction counts and costs

- 'Summ-Junction' / 'Abs-Junction' sheets: count junctions by type in the workbook. Emit `feature_count` records (`doc_type` `cost_estimate`, kinds `major_junction` / `minor_junction`) so `SUM-FEATURES`-style rules compare them.
- Add `SUM-FEATURES-WORKBOOK` (match, workbook vs Main Report, orange cap).
- **Known (seen):** Main Report 49 minor / 3 major; deck 26 minor + 23 below grade separators. See what the workbook says.

## T3: project cost in the economic analysis equals the estimate

- Main Report Chapter 13 (around p. 56) gives the EIRR / NPV. Find the capital cost the analysis used (financial or economic cost; an economic cost is often financial × a conversion factor, so the analysis must state which).
- **Rule `ECON-COST`** (match, Major, orange cap "economic cost may legitimately differ from financial cost by a stated factor"). If the analysis states no cost, the outcome is red ("not found"), which is honest.

## Tests (`tests/test_cost_batch.py`)

- Workbook recap lines with the exact values above, all verified.
- Forest-LA and UTILITY totals.
- The deck land table total records.
- Synthetic tests for each new rule.

## Done when

- The rules are visible in `tools/outcomes.py` and every finding is confirmed against its cell, page or slide.
- The PR explains that the Main Report is the outdated cost document.
- The README and checklist are updated (S4, S11, S13, S15, P2, P8, Q4, N10, F5, T3).
- The full suite passes and the PR uses the template.
