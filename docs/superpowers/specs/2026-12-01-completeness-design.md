# Batch 3: completeness and project description

**Date:** 1 Dec 2026. **Checklist:** A3, A4, A5, B1, B4, B6, B11, V2, V3.

## Found in NH-753B

- The package contains 15 files. None is a separate Drainage Design Report,
  Engineering Report, geotechnical appendix or field-data appendix volume.
- Main Report p. 9: the consultancy title states the name and scope of the work;
  the introduction names NHAI and its jurisdiction, the districts, and the existing
  start/end chainages. P. 13 has a Key Plan; p. 46 has a Nos. of Villages column.
  No Annual Plan, development-plan provision, scheme sanction or Bharatmala
  statement was found. A widening scheme is not a funding-plan provision.
- Main Report p. 11, Tables 2-1/2-2: existing length 56.355 km; two lanes with
  paved shoulders; flexible pavement; ROW bands of 13.00 and 43.35 km; existing
  major/minor bridges. The ROW lengths sum to 56.35 km (difference 0.005 km).
- **Correction to the batch notes:** Main Report p. 12 explicitly states
  "Rail Crossings along ROW | Nil" and "ROB = Nil". Level crossings must be
  reported as found, not as a missing item.
- Main Report p. 39 states Seismic Zone III, rain fall in the rainy season, and
  maximum/minimum temperatures of 45/12 degrees C. No geological survey/map or
  wind statement was found. Physiography alone is not a geological survey.
- Six documents' title ranges agree at design chainage 116+670 to 172+900.
  Main Report p. 26 Table 6-1 separately ends at 172+898. That table discrepancy
  is an observation only; this batch compares the existing title-range facts.
- P&P has 83 A3 PDF pages (1191 x 842 pt). P. 1 is a cover. P. 2 states
  "PLAN: 1:2700 PROFILE:HOR: 1:3000 VER: 1:300". Other sheets include plan-only
  and service-road sheets; missing profile scales must remain visible as skips.
- P&P, TCS and road-furniture drawing titles establish three drawing kinds.
  Symbols/labels for a bridge, junction or bus shelter on a plan are not a
  separate general-arrangement or facility-layout drawing.

## Sources and confirmed requirements

- `references/nhai/tor.txt`, TOR 10.7(1), printed p. 83: submission includes
  "Engineering Report, Drainage Design Report".
- TOR 10.7(3)(i), p. 84: field studies/investigations and preliminary design
  input data are submitted "in a separate volume as an Appendix to Main Report".
- TOR 10.7(3)(ii), p. 84: the sub-soil exploration report is an appendix to the
  Design Report, with boring details, analysis and selection of parameters.
- `references/nhai/sp19_2001.txt`, Appendix 9 / section 17.2.2(i)-(ii): name and
  scope, authority and plan provision. RFP Appendix VII S1-2.4 to 2.13 and
  S2-7.4/7.5, S4-4.6/4.7 describe location, existing road, geology and climate.
- TOR 10.7(3)(ix), p. 85: "1:250V and 1:2500H scale to cover one km in one
  sheet". P. 86: "All drawings will be prepared in A2 size sheets."
- **Limits to confirm:** no source permits 1.1 km per sheet. The requested
  `PP-KM-PER-SHEET` rule therefore ships disabled, retaining the proposed 1.1 km
  limit and clearly identifying the missing authority for that allowance.

## Records and verification

| Record | Fields | Evidence |
|---|---|---|
| `report_item` | kind, name, found=yes | First substantive matching statement/title per kind per document; PDF page/box or verified supplied filename |
| `existing_row_length` | bands_km, existing_km, difference_km | ROW table-cell lengths and independently stated existing length; derived values list every input |
| `drawing_sheet` | page, name, paper, paper_size, width_pt, height_pt, scale_h, scale_v, plan_scale, from_km, to_km, span_km | PDF page dimensions, cited scale labels and stated sheet ranges |
| `project_limits` (existing) | start_km, end_km | Existing verified title-range facts, now also flattened |

PDF dimensions use an explicit metadata extraction method. Verification reopens
the cited page and compares its actual dimensions; paper classification depends
on those two verified inputs. Text facts continue to use ordinary box checks.
ISO A1/A2/A3 classification permits 2% dimension variation, independently of the
TOR's paper requirement. Unrecognised sizes are not silently called A2.

`report_items.yaml` holds readable names, detection expressions and clauses.
Contents-page entries, generic requirements and unrelated uses of words such as
"scheme" do not prove that a statement or drawing has been supplied. Drawing
detection uses filenames and actual titles, not legends or feature labels.

## Links

Pairwise `project_limits` links connect title ranges, including different files
of the same document type. `LIMITS-MATCH` compares both endpoints within 0.0005 km.
Existing link types and parser outputs are preserved; the new records and links are additive.

## Rules

| Rule | Check | Severity | Confidence |
|---|---|---|---|
| COMP-REPORTS | Four separate report/appendix types present | Major | Inventory coverage green; missing documents explicit |
| COMP-DESCRIPTION | Name/scope/authority/plan provision in Main Report | Major | Missing statements orange findings |
| COMP-LOCATION | Chainages, districts, villages, location-map caption | Major | Presence only; map adequacy still manual |
| LIMITS-MATCH | Every pair of title ranges agrees | Major | Verified numeric evidence |
| COMP-EXISTING | Existing lanes, pavement, ROW, bridges and rail crossings | Major | Presence only |
| EXIST-ROW-LEN | Sum of stated ROW-band lengths vs existing length, within 0.01 km | Minor | Rounding comparison, cited arithmetic |
| COMP-GEO-CLIMATE | Geology, seismic zone, rainfall and temperature stated | Major | Presence only |
| COMP-WIND | Wind information stated | Advisory | Optional information; orange finding |
| PP-PLAN-SCALE | Horizontal plan scale equals 2500 | Minor | Unreadable scales skipped, partial coverage orange |
| PP-SCALE | Horizontal profile scale equals 2500 | Minor | Unreadable scales skipped, partial coverage orange |
| PP-SCALE-V | Vertical profile scale equals 250 | Minor | Unreadable scales skipped, partial coverage orange |
| PP-PAPER | Page dimensions classify as A2 | Advisory | Orange: a reduced print may have been submitted |
| PP-KM-PER-SHEET | Sheet span at most 1.1 km | Minor | Disabled: limits to confirm |
| DRAW-SET | Eleven drawing kinds present anywhere in package | Major | Missing titles are orange findings |

`required_item` accepts `doc`, `kinds` and optional positive integer `min_count`.
It emits one hit for each kind below that count. Counts are independent document
mentions, with one record per kind per file. Missing or wholly unreadable source
documents give red outcomes and no unsupported absence findings. Readable
documents give looked-for/found/missing counts, and partially unreadable documents
give orange coverage. Package outcomes list found drawing kinds and source files.

## Honest limits and generality

- Presence does not establish engineering adequacy, approval, correct appendices,
  a map on both required administrative scales, or a 50 m cross-section interval.
- Rainfall text on p. 39 establishes a statement, not numerical rainfall data.
- Cross-section drawings qualify as the 50 m kind only if the title also states
  that interval. Standalone facility/GAD titles are required; symbols do not count.
- Required report classification uses standard title words on the first two PDF
  pages and filenames. A differently worded/unreadable title remains missing.
- Existing parser outputs and rule IDs remain intact. Four new required document
  types intentionally expand coverage's missing-required list, while COMP-DOCS
  continues to check its original eleven types.
- Parser caches and coverage reports for this batch go into a temporary directory.
  Only `out/nh753b.db` is rebuilt. The shared test fixture uses temporary output
  too, to honour the owner's restriction on all other files in `out/`.

## Verification sequence

Real-sample tests first (including exact pages and source verification), observed
failure, implementation, focused tests, package rebuild, outcomes inspection,
visual inspection of every finding's cited sheet/title, README/checklist updates
with calculated counts, then the full suite and a single batch commit. Existing AI checks on main are retained. With no
remote, the PR description is saved as `docs/codex/pr-batch-3.md`.

## Source review and necessary compatibility changes

All 83 P&P page title blocks, 58 road-furniture titles and 20 TCS titles were
rendered and inspected. The Main Report cover and relevant location, road-inventory,
climate and land pages were opened. The 19 new findings comprise four missing
reports, three missing statements, eight missing drawing titles and four grouped
sheet-format findings. Absence findings mean not found in the inspected inventory
or readable text, and remain subject to an officer's review.

New guards reject future requirements and explicit unavailable/not-provided text
as evidence of supply. Tests also preserve COMP-DOCS evidence payloads and prevent
incomplete chainage endpoints from giving a green comparison. Existing test changes
are limited to the four intentionally added required document types, counting the
two disabled rules, allowing absence findings without numeric facts, and routing
the shared package fixture's cache/reports outside protected `out/` files.

Explicit negative statements (including “No location map” and “not yet available”) must not establish presence. Drawing title blocks embedded in any PDF can establish a drawing kind; ordinary report prose cannot.

Pair orientation must agree between match findings and coverage counters even when an officer narrows only one side of a wildcard range comparison. The regression test failed before the orientation fix. Existing named-document comparison orientation is preserved.
