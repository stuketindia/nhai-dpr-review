# Project summary: feature counts and cost abstract

**Date:** 1 Dec 2026. **Asked by the user:** automate every checklist item that code can do, starting now. This batch covers checklist rows F5, K10, M8 (counts across documents), S11 and S13 (cost abstract), and B5 / P8 / Q4 (summary figures).

## Found in NH-753B

- **Main Report:**
  - p. 26, Table 6-2 "Key Features": "Major Bridges 05 Nos.", "PUP 12 Nos.", "Box Culverts 94 Nos." …
  - pp. 57–58, project summary, two columns "Current road | Proposed": "Box Culverts (Nos.) 21 92", "Bus Bays/Shelters (Nos.) - 07 Bays / 20 Shelter" …
  - pp. 51–52, Table 10-1 cost abstract, in rupees: sub-estimates, Total Civil Cost, Labour Cess @ 1%, and lettered and roman lines such as "iii Financing Cost @ 1.5% on Debt (70% of (A))", "(C) Total Estimated Project Cost (A+ii+iii+iv)".
- **PATSC deck (presentation):**
  - slides 15–17, "Proposed Features" in Description | Features tables: "Total = 03 Nos.", "VUP – 07 Nos. LVUP – 12 Nos. PUP – 13 Nos.", "Bus Shelters: 20 Nos. & Bus Bays: 07 Nos.";
  - slides 25–27, the same cost abstract in crore.

## Records

| Record | Fields | Source |
|---|---|---|
| `feature_count` | kind, count | One per table and kind, in the Main Report and the presentation. The kind comes from the description cell, or from keywords inside the value cell when one cell lists several kinds. The count is "Total = N" if present, otherwise the first number. With "Current / Proposed" columns, only the Proposed column is used; with several number columns and no "Proposed" header, the row is skipped. "-" means none stated (no record). |
| `cost_line` | ref ((A)…(E), i…xi), head (sub-estimate kind from a word list), label, amount_cr, pct, base, expected_cr, excess_cr | Cost abstract rows in the Main Report and the presentation. Rupees are converted to crore; the header "(Cr.)" or "Crore" means crore. |

**Expected value of a line**, only where the label states it fully:
- "@ p% on (X)" or "@ p% of (X)" gives p % × X;
- "70% of (A)" inside the base multiplies by 0.7;
- "with GST" multiplies by (1 + the GST rate stated in the same abstract);
- "(A+ii+iii+iv)" in the label gives the sum of those lines.
- "p.a." lines (interest, escalation) depend on a construction period the abstract does not state, so they are **not checked**. The same applies to lines whose base is not a bracketed line reference ("on Civil Cost", "Labour Cess @ 1%").

**Allowed difference:** half the printed unit for each term, plus the same for the line itself. One rupee in the Main Report, 0.01 crore in the deck. The expected value cites its inputs, so it is only as verified as they are.

**Presentation sources:** slide, table number, row and column. Verification re-opens the deck and compares the cell text (new: until now PPTX facts had no fine check).

## Links

- `feature`: two `feature_count` rows of the same kind, in different documents or different tables of one document.
- `cost_line`: two cost lines with the same ref, or the same head, in different documents.

## Rules

| Rule | Check | Severity | Confidence |
|---|---|---|---|
| SUM-FEATURES (new) | Count of each feature equal in the Main Report and the presentation | Major | orange: documents may count differently (e.g. viaducts as major bridges) |
| SUM-FEATURES-MR (new) | Count of each feature equal across the Main Report's own tables | Minor | orange, same reason |
| COST-ABSTRACT (new) | Each cost line equals what its own label says (excess ≤ 0) | Major | green |
| COST-MR-PATSC (new) | Cost abstract lines equal in the Main Report and the presentation (± 0.006 crore) | Major | green |

PDF-TOTAL also runs on the Main Report's tables (sub-estimates vs Total Civil Cost, land table totals).

## Generality

- Feature words are the standard NHAI/IRC names (VUP, LVUP, PUP, major/minor bridge, box/pipe culvert, flyover, viaduct, FOB, toll plaza, bus bay, bus shelter, truck lay-bye, major/minor junction, junctions below grade separators).
- The cost abstract follows MoRTH's total-project-cost format: lettered totals, roman centage lines with "@ p% on (X)".
- A DPR that words these differently gets red "layout not recognised", never a silent pass.
