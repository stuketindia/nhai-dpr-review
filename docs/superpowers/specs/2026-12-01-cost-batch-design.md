# Cost estimate, centages and pre-construction costs (batch 5)

## Evidence and scope

Checklist S4, S11, S13, S15, P2, P8, Q4, N10, F5 and T3. Main includes
batch 3 (PR #5) and the names/recovery agent before this branch starts.

The sample workbook's `RECAP (HAM)` has two amount columns (C rupees, D
crore), followed by old/difference columns. Read the first current amount
column and its unit. Rows 22–26 are a hidden older layout: escalation at
5% for four years is zero. Keep that as an observation, not a second live
centage. Select references in the final block, beginning at Labour Cess
and ending at Total Project Cost; retain civil sub-estimates before that
block. Never choose by row number. Multiple final blocks are ambiguous
and must not silently become one authoritative estimate.

The workbook also contains an EPC alternative with a different total and
Roman reference meanings. Where multiple recap sheets exist, this batch
selects the unique project-finance layout with an explicitly labelled
Financing Cost (matching the financial heads used by Main/deck). If that
does not distinguish exactly one, no cost comparison is made. The alternative
EPC model is not mixed into the linked references or declared authoritative.

Confirmed workbook cells: C10 667749148.14 (grade separated structures),
C20 9010982 (bus bay), C21 7900795909.508741 (civil), C29
8403532682.163151 (A), C33 82958357.04984178 (iii), C35
10643407686.767256 (C), C45 12525810372.642488 (project). The deck uses
66.77, 0.90 and 790.08 Cr; the Main Report 66.96, 0.7884312 and
790.15238210 Cr. This identifies the Main Report's cost abstract as outdated
relative to the workbook/deck, subject to rounding and specific findings.
The label arithmetic also checks the final total, whose printed label
includes B twice through C: do not hide this existing error.

`Forest-LA`: J9 351253980 Rs forest/afforestation, K20 526926550 Rs
land acquisition. D5 reserved 62.76 ha, D6 protected 43.6806 ha, C19
private 68.222 ha. `UTILITY` F77 says 100000000 Rs, versus recap C28
423728813.55932206 Rs. These are different estimates; do not substitute
the adjacent 500000000 old amount or invent a tax adjustment.

`Summ-Junction` S3:U4 states Major / 150 / 5 and Minor / 50 / 129.
The middle values are lengths, not counts. Those counts conflict with the
Main Report's proposed 3 major and 49 minor junctions; the sheet also has
apparently unrelated road labels. Report the conflict with an orange cap,
without deciding which list is authoritative.
The U3/U4 cells have COUNTIF formulas whose criterion points to their Major/
Minor labels. Preserve and verify those formulas as evidence of the column's
role; an unlabelled pair of numbers alone is not a count. Cached values are
read as submitted, not recalculated. Material searches include blank gaps,
up to 5,000 rows and 128 columns in each supplied worksheet.

The normative 10–15% range and adopted 10% statement are in the deck's
slide 35. The workbook's Normative sheet has comparison rows and broken
references, but no such adopted-range statement was found. Parse statements
where present; absence in one source must remain visible.

Main Report p.56 gives aggregate Cost Streams 806.79 Cr, not an explicit
capital cost or conversion factor. Do not equate that aggregate to the
construction estimate. ECON-COST remains red when no capital cost is read.
Deck slide 12 places Total Land Required first: 222.5498 + 69.4077 =
291.9575; existing + forest + private + government is also 291.9575.
The existing/government amounts are merged across district columns. District
column totals cannot allocate those shared amounts: retain their printed
totals without computed differences, so coverage is orange rather than emit
false district discrepancies. Traffic slide 8 uses the label Total ADT.

## Records and links

- `cost_line`: reuse existing fields and arithmetic; add rate_pct and base
  from the stated label. Add semantic heads to referenced preconstruction
  lines without removing their references. Workbook amounts are normalized
  to crore and cite original cells. Cost links pair identical references or
  heads across documents, preserving the original Main/deck outputs.
- `cost_subestimate`: head, name, amount_cr; links to workbook abstract
  lines of the same head through a dedicated comparison table/link.
- `normative_cost`: adopted_pct, lower_pct, upper_pct, outside_pct derived
  from the DPR's own stated range, never a current statutory rate.
- `escalation_statement`: label, rate_pct, amount_cr; preserve old
  zero rows separately. A per-document summary counts distinct active rates.
- `material_qty`: material, qty, unit. Only a quantity column and a mass/
  bags unit on a material row count; rates per tonne, concrete volumes,
  percentage mix designs, GFRP and geogrids are not steel quantities.
- `report_item`: reuse batch 3 for positive cost-head and material presence,
  escalation with a rate (including a zero-valued active line). Extend required_item to explicitly named multiple
  source documents, and read verified workbook cells as workbook readability.
- `land_area`: add forest_reserved and forest_protected diversion kinds;
  preserve existing forest acquisition facts; workbook private uses existing
  private kind. Standard reserved/protected prose and table labels only.
- `feature_count`: workbook junction count statements; use existing kind
  links. No inferred count from an unlabelled numeric column.
- `table_total`: PPTX table totals by label in rows or columns, including a
  first-row total. Cite component cells, with derived sum/difference inputs.
- `economic_cost`: explicitly stated capital cost only, with the labelled
  basis. Conversion factors remain manual. Link to workbook total project cost; orange cap.

New sheet/title/header recognition lives in vocab_names.yaml, with describe
and examples. Parsers use names.match/find_sheet. Recovery Expect entries
cover each independently empty source group and amount/quantity headers;
variant tests rename workbook sheets/headings, show failure when semantic
names are removed, then verified recovery through aliases. A sheet rename
alone must not defeat a recognizable title. ai_review.py is unchanged.
The recovery candidate budget retains all 77 sheet labels by shortening each
sheet context to 60 characters; previously it stopped after 50 and could not
offer the late utility sheet. Cost expectations rerun the complete cost parser,
and verified dependent presence/comparison records accompany recovered values.
The end-to-end renamed utility test verifies the downstream comparison too.

## Rules

| Rule | Check | Severity | Confidence |
|---|---|---|---|
| COST-MR-WORKBOOK / COST-PATSC-WORKBOOK | Amounts agree within 0.006 Cr | Major | verified comparison; missing values partial |
| COST-RATE-MATCH | Stated rates/bases agree across abstracts | Major | comparison only, not rates in force |
| COST-LABOUR-CESS | proposed 1% construction-cost cess | Major | disabled: limits to confirm; Act text unavailable locally |
| COST-NORMATIVE-RANGE | Adopted percentage within DPR's range | Minor | DPR self-consistency, not circular compliance |
| COST-ESCALATION | A rate-bearing escalation statement exists | Major | presence, not correct period/rate |
| COST-ESCALATION-ONE | Distinct nonzero escalation rates <= 1 per document | Minor | officer reviews multiple bases/periods |
| COST-HAS-LA / COST-HAS-UTILITY / COST-HAS-ENV | Positive cost heads in Main Report and deck | Major | presence only |
| COST-SUBEST-MATCH | Supporting total equals workbook abstract | Major | verified, both bases shown |
| LAND-WORKBOOK-MR | Matching land kinds agree | Major | orange: different area bases possible |
| BOQ-MATERIALS | cement, steel and bitumen quantities stated | Major | partial work-item quantities do not prove package-wide totals |
| SUM-FEATURES-WORKBOOK | Junction counts agree | Major | orange: different scopes/stale sheets possible |
| ECON-COST | Explicit analysis capital cost vs workbook | Major | orange: economic/financial bases may differ |
| COST-ABSTRACT / PDF-TOTAL | Existing checks also cover workbook/PPTX | existing | skipped arithmetic remains visible |

## Authority, limits and generality

WM 3.10.1.2(r), printed p.36: “Besides the quantities of various items of
work, BOQ also give the quantities of major materials like, cement, steel
and bitumen likely to be required for the work in order to arrive at their
reliable percentages, required to be given in the Price Adjustment Formula.”
RFP Appendix VII S2-13.2 lists Escalation under Cost estimates. Other checks
are document consistency and checklist requirements, not invented limits.
Current contingency, supervision, escalation, O&M, financing and IDC rates
are not in references; COST-RATES stays manual. Labour-cess Act text is not
available there; its rule ships disabled with “limits to confirm”.
The existing cost arithmetic cannot establish GST's ambiguous “Civil Cost”
base or per-annum durations; those remain skipped, not assumed to be covered
as the guide suggests. The economic comparison does not apply a guessed
conversion factor. Structured cost/material vocabulary extends the batch 3
dictionary without adding new narrative regexes; its text-vocabulary coverage
test now distinguishes structured kinds from heading/statement kinds.
Rate/base coverage requires all three abstracts. A pair is completely checked
only when both rate and base were read on both sides; a missing base is partial,
and a missing source abstract is red.

Only this real package validates these formats. Sheet names, headings,
locations and amounts are not embedded in parsers; alternate labels can be
approved via names/recovery. No claim of complete economic analysis,
verified statutory rates, full material totals, or adequate mitigation scope.
