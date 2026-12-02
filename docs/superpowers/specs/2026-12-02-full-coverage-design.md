# Full coverage: finishing the 39 partly checked items and giving every unchecked item support

**Date:** 2 Dec 2026. **Asked for:** "do the 39 partly ones fully, and we will try to give some ai or hybrid support on those 70 not at all ones also, nothing to left". Built by Claude.

## What "fully" means here

The AGENTS.md rules still hold: no NH-753B values in `src/`, every value cited, no silent pass, no invented limits. So each item gets the strongest honest check:

1. **Code** where the answer is in the DPR's own numbers, tables or text. This is green, orange or red, and it runs without a key.
2. **Hybrid**: code checks that the thing is present (a `required_item`, red "not found" if absent). An AI rule then judges what it says (orange at best).
3. **AI only** where no reliable text marker exists.

Where a limit comes from a code that is not in `references/` (IRC:5, IRC:58, IRC:78, IRC:SP:84, IRC:SP:13, the EIA Notification 2006), the limit rule ships with `enabled: false` and "limits to confirm". The AI rule asks whether the DPR itself states and meets the requirement. The checklist row says which part is code, which is AI and which is switched off.

The checklist's "Can the tool do it?" column does not change. "Judgement" items stay judgement: the tool shows the evidence and the AI's reading, and the officer decides.

## Delivery: two PRs (AGENTS.md: one batch per PR)

Batches 9 and 10 share the cost workbook reader, so they ship together as one PR: the 39 partly checked items. Batch 11 is the second PR.

| Batch | Items | Kind |
|---|---|---|
| **9: the cost estimate workbook** | K10, F5, B5 (what batch 5 does not cover); a new data-quality check | code |
| **10: the rest of the 39** | A4, A5, A11, B1, B4, B6, B11, B12, C1, C5, C13, C16, D4, D11, D12, E1, E17, F1, G8, G11, G24, G25, J4, M8, P2, P4, R1, S3, S11 (rates), U5, V2, V3, V4, V5, V7 | code and hybrid |
| **11: the 70 not checked** | every remaining "No" row (66) | AI for each; a presence check for 37 |

S13, S15, P8, Q4 and N10 are covered by Codex batch 5 (PR #12). S4 and T3 are partly covered by it, and get AI checks in batch 11.

## Batch 9: the cost estimate workbook

**What batch 5 already covers.** Codex batch 5 (PR #12, merged first) covers:
- recap vs Main Report and PATSC (`COST-MR-WORKBOOK`, `COST-PATSC-WORKBOOK`);
- the provision lines (`COST-HAS-*`, `COST-ESCALATION`);
- the utility, land and forest sub-estimates (`COST-SUBEST-MATCH`, `LAND-WORKBOOK-MR`);
- material quantities (`BOQ-MATERIALS`) and the analysis cost (`ECON-COST`).

The equivalent rules first built here (`COST-MR-CE`, `COST-PATSC-CE`, `COST-UTILITY-SHEET`, `COST-PROV-*`, `LAND-CE`) were dropped when this batch was rebased onto it.

**What this batch adds:**
- **Structure and junction lists (K10, F5).** Every sheet whose header has a serial number, a chainage and a type column is read row by row (`cost_list_item`, keyed by sheet and row). The design chainage is used where there is one; a blank proposed type falls back to the existing type.
- **Counts per sheet.** Structures of each kind are counted per sheet, with repeats of one kind within 50 m merged. A count is verified only if every row it counts lies inside the project limits. `SUM-FEATURES-CE` compares verified counts with Schedule B (`verified_only`, one finding per sheet).
- **COST-FOREIGN-CHAINAGE.** List rows outside the project's stated design chainage range are flagged, one finding per sheet (`within_range` against `project_limits`, `group_by: sheet`). These suggest a sheet carried over from another estimate.
- **LEN-CE (B5).** The workbook TCS schedule's total length against the Main Report.

**NH-753B results:**
- 7 sheets have rows from outside km 116.67 to 172.90: the structure summary (km 1 to 38), the junction list (km 2.85 to 72), the minor and major bridge sheets, and an ROB at 25+941 on a road with no railway crossing.
- `SUM-FEATURES-CE`: box culverts 95 in the 'Culvert' sheet vs 92 in Schedule B; the 'CD Works' sheet is an older list.
- `LEN-CE`: the workbook's TCS schedule covers 34.723 km of 56.23 km.

## Batch 10: the rest of the 39

| Item | Code part (new) | AI or hybrid part |
|---|---|---|
| A4, A5 | — | AI: is the sub-soil report an appendix to the Design Report; is there a separate field and design data volume? |
| A11 | — | AI: does each report say it was checked and reviewed (checked by, approved by, QA statement)? |
| B1, B4, B6, B11 | — | AI on adequacy, each with the statements already found as its passages |
| B12 | presence: existing-structures map or survey (huts, buildings, temples) | AI |
| C1 | a direction-wise count statement in the Traffic Report (`TRF-DIRECTION`, orange) | — |
| C5 | VDF results by axle configuration (`TRF-AXLE-CONFIG`) | — |
| C13 | PCU given for every projected year (`TRF-PCU-PROJ`) | — |
| C16 | — (the two reports' tables use different station names; left to the AI) | AI |
| D4 | — (NH-753B prints no benchmarks, so a spacing check could not be tested on the real sample; `DRAW-BM` already reports them missing) | AI: 250 m, RCC pillars, GTS |
| D11, V4 | presence: strip plan and linear chart labels (ROW, widening side, junctions, structures) | AI |
| D12 | — (the P&P prints E= / N= labels, but tying each to its point needs the drawing layout) | AI |
| E1, E17, U5 | — | AI: standards stated and cited; deviations listed with reasons. The width and sight-distance limits wait for IRC:SP:84 (switched off) |
| F1 | every junction row has a type (`JN-TYPE`; a numbered row with a blank type is now read) | AI: improvement design given |
| G8 | — | AI: borrow source and effective CBR method |
| G11 | — (a combined VDF needs the class weights, which the reports print only as a percentage table) | AI |
| G24 | — | AI: rigid design per IRC:58 (thickness check switched off: IRC:58 not in `references/`) |
| G25 | — | AI |
| J4 | — (HFL presence is already `STR-HFL-*`) | AI: levels and freeboard (IRC:5 not in `references/`) |
| P4 | dates of 3a, 3A, 3D and 3G read where stated | AI |
| R1 | — | AI: EC need assessed, including the extra land width (EIA Notification not in `references/`) |
| S3, V7 | every BOQ line names its specification clause (`BOQ-SPEC-REF`, one finding per sheet) | AI |
| M8 | facilities priced by number ('7 Nos bus lay bay') in the abstract sheets the recap uses, against Schedule C (`SUM-FACILITIES-CE`) | — |
| P2 | each land table's parts (existing, forest, government, private) add up to its total (`LAND-SUM`) | — |
| S11 | — | AI: the basis stated for each centage rate |
| V2 | `PP-KM-PER-SHEET` switched on at 1.0 km. TOR 10.7(3)(ix) says "to cover one km in one sheet"; only the unsourced 1.1 km allowance was the problem | — |
| V3 | cross-sections every 50 m and a working drawing for each structure, counted against the structure list | AI |
| V5 | footpath, drain and street lighting labelled on the TCS drawings (`TCS-URBAN`; NH-753B sheet 8: 'DRAIN CUM FOOTPATH', 'STREET LIGHT') | — |

## Batch 11: the 66 items not checked (the 70, less N10, P8, Q4 and S15, which batch 9 finished)

**What each item gets.** Every item gets an AI rule `AI-<item>`: the checklist question, put to the documents most likely to answer it. 37 of them also get a presence rule `HAS-<item>` (`required_item`, doc `package`, orange cap). It looks for a statement naming the thing in the reports' text, using 34 new markers in `report_items.yaml`. A statement of a requirement ("shall", "to be") never counts. The generator is kept with the PR notes, not in `src/`.

**Markers tightened after reading the NH-753B hits by eye:**
- `homogeneous_sections` now needs the basis ("based on deflection / condition / CBR"). The Main Report's "homogeneous section" is a traffic section (HS-1, HS-2).
- `compensatory_afforestation` needs "plan / scheme / land / site / area". The Main Report has only the cost line.
- `emp` is looked for in the reports, not the schedules. Schedule C says the concessionaire "shall implement" the EMP.

**NH-753B presence results.** Found:
- Main Report: the inventory and condition survey (p. 20), borrow areas (p. 53), the EIA chapter (p. 38), EIRR (p. 56);
- Pavement Design Report: the design calculations (p. 33);
- Schedule B: the work zone traffic management plans (p. 58);
- Schedule A: the utility relocation plan, listed as enclosed (p. 14);
- Schedule D: the MoRTH Specifications (p. 2).

Not found, so red "not found": QAP, inception and compliance reports, peer review, test pits, roughness, deflection, boreholes, IRC:78 investigation, hydrology study, mass haul, lab tests, water tests, RAP, public consultation, landholdings, cadastral maps, tree felling list, LA plans and others. These volumes are not in the package.

**Limits that stay.**
- E14: the widths are not compared by code (IRC:SP:84 tables are not in `references/`). The AI asks whether the DPR states them against the manual.
- A18: drawn symbols need an engineer.
- J9: code waits for Codex batch 5.
- S4: the workbook's material quantities are not read as text.

## Not in scope

The 11 items that are manual or switched off in the tool, and E14 (skipped by the user).
