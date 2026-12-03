# DPR Review: machine-assisted appraisal of highway DPRs

NHAI Hackathon 8.0 entry. The tool reads every file in a Detailed Project Report package, checks every value
against the codes and against the other documents, and gives the officer cited findings to accept, edit or reject.
It assists the DPR experts; it does not replace them.

## Run it

```bash
uv sync
uv run python -m dpr_ingest run data/extracted --db out/nh753b.db   # read the package (≈1–5 min)
uv run python -m dpr_ingest dashboard                                # open http://127.0.0.1:8800
```

Set `GEMINI_API_KEY` before `run` to also read the pages that are pictures and the design values written in prose.
Without it, everything else still runs and the dashboard says which pages were not read.

## What the officer sees

| Screen | What it is for |
|---|---|
| Overview | The road itself: open findings plotted by chainage, how sure the tool is (green / orange / red), what was found, and what was read. |
| Checks | Every check, and what it could check on this package: green (checked fully), orange (checked partly, with counts) or red (not checked by the tool, and why: document missing, read but none of this kind, layout not recognised, switched off, or not automated yet). Nothing is skipped silently, on any DPR. |
| Findings | The review inbox. Each finding shows the evidence side by side (the PDF page or Excel cell, highlighted), the clause, the suggested action, and Accept / Edit / Reject. |
| Rules | Every check, its limit and its source clause. Change a limit, switch a rule off or add a rule without code. Each change asks why, is versioned, and can be previewed ("4 findings → 0") before saving. |
| Documents & data | Every value read from the DPR, in tables; click any value to see it highlighted in its source. |
| Assistant | Ask about the DPR in one chat. Tag a question with a document, a group of checks, one check or one finding to keep it to that, or ask without tags about the whole package. Every statement cites a passage (its quote must be found, visible, on the cited page or slide), a verified fact or a finding; any citation the tool cannot confirm is removed, and an answer with none left says "not found in the documents". Written answers need `GEMINI_API_KEY`; without it the assistant lists the matching passages, facts and findings. "Ask about this" links sit on each finding and check. |
| Search | Find any chainage or phrase across all documents. |
| Export | The observation letter (.docx, accepted findings only) and the findings register (.xlsx). |
| Project | Upload a package (files or a .zip), project settings, run history. |

## How it avoids hallucination

1. **Values are copied, not guessed.** About 99 % of the sample is born-digital, so values come from the PDF text layer
   or the Excel cell. Every value is stored with its page and box (or sheet and cell) and **re-checked at that exact place**
   before it is kept. Values that are not where we say they are are rejected.
2. **Rules are code plus data.** No AI model decides pass or fail.
3. **AI is used only where it must be** (pictures of tables, prose), and anything it returns must be found
   word-for-word on the page, or it is rejected.
4. **Every finding carries a confidence level and its reason:**
   - 🟢 *Confident*: every cited value verified at source, read exactly, plain rule.
   - 🟠 *Partly confident*: a value flagged for a check, an AI or image reading, an absence ("no matching label on the
     drawing"), a loose cross-document match, or a rule that is an interpretation.
   - 🔴 *Not confident*: a value the tool could not read reliably. The officer must read the source.
5. **Nothing is "fixed" to make documents agree.** Disagreements between documents are the findings.
6. An exception agent re-reads suspected reading errors. It may only re-locate the same value; it can never choose a
   different one.

## When a DPR names things differently

Sheet names and table headings the parsers look for are in `src/dpr_ingest/vocab_names.yaml`. If a document gives none of the data it should (say the curve sheet is called "Horizontal Alignment Report" instead of "HCR Data"), the build lists it in `coverage.json` (`missing_expected`). With `GEMINI_API_KEY` set, the **recovery agent** asks the AI which of the document's own labels is the missing one. The code then re-reads the data with that label and verifies every value at its source. Anything read this way stays orange until an officer approves the name on the Project page; after that the name is used like a built-in one. It covers sheet names, curve-report column headers, schedule column labels, clearance/feature/cost-amount headings, and files the tool cannot classify (the AI names the kind of document; it is kept only if that kind's parser reads at least 3 verified records).

## Rules shipped (editable)

357 checks: 184 automated, 157 **AI checks** (run when `GEMINI_API_KEY` is set; answers kept only with quotes found on the page, always orange) and 13 listed as **manual** and 3 switched off until their limits are confirmed (manual: road signs, markings and crash barriers
(drawn as symbols), rest of Schedule C, survey completeness). Pavement layers are checked across the Pavement Design Report, the TCS drawing labels
and the BOQ measurement depths; land figures, design and existing length, toll plaza spacing (60 km) and clearance status are compared between the Main Report and the PATSC deck; junction lists are compared between Schedule B and the Main Report. Road furniture
drawings are checked for Schedule C bus shelters (chainage and side) and for curve data against the curve report. Their signs are read by **computer vision**: each sheet is rendered without its satellite photo, chevrons, hazard markers, red-bordered triangles and red-ringed circles are found by colour and shape (rotation-proof), each sign is found again at a second resolution before it is kept, counted once on the sheet whose chainage range holds it, and compared with the workbook's sign schedule (`SIGN-DRAWN-PRICED`). The Main Report's declared design speed, pavement values
and code editions are checked against the curves, the Pavement Design Report and the codes the rules use. Pavement and traffic checks recompute the MSA table
year by year (IRC:37-2018 eq. 4.5), the PCU projection, the 90th-percentile CBR, and check LDF, growth, design period
and adopted design traffic against IRC:37-2018, and capacity against IRC:64-1990 (codes in `references/irc/`). Manual checks always show red with what the officer has to check and in
which file, so the list of checks is complete from day one. Automated rules come from **IRC:SP:84-2019** (four-laning manual, official text) and **IRC:SP:23** (vertical curves):
curve radius (absolute 250 m / desirable 400 m), design-speed deviations listed in Schedule D, superelevation,
gradients (2.5 % / 3.3 %), crest and sag K-values (from SSD), VUP/LVUP/SVUP clearances, pipe culvert diameters,
plus cross-document checks (Schedule B vs drawings, drawings vs curve report, TCS schedule vs cost estimate),
BOQ arithmetic and spreadsheet errors, and package completeness.

Batch 3 adds separate-report inventory, cited Main Report statements, title-range consistency,
ROW-length arithmetic, drawing-title completeness, and plan/profile scales and PDF paper size.
Missing statements or drawing titles require officer confirmation. Of the 89 deterministic definitions,
`GEO-VC-MINLEN`, `KMZ-MARKERS` and `COST-LABOUR-CESS` remain disabled until their limits are confirmed; the KMZ's
chainage markers sit up to 15 m off their chainage in both directions (label positions), which no code gives a tolerance
for, and the local references do not establish the cess rate. `PP-KM-PER-SHEET` is on at exactly one km per sheet
(TOR 10.7(3)(ix), "to cover one km in one sheet"), with no unsourced allowance.

Batch 5 compares the workbook's final cost recap with the Main Report and deck, supporting utility/land/forest
estimates, stated rates and bases, normative provision ranges, principal material quantities and junction counts.
It also checks unambiguous PowerPoint table totals. Current statutory rates (the labour cess rate is not in
`references/`), economic conversion factors and aggregate price-adjustment material quantities still need officer review.

## On the NH-753B sample

261 findings after the batch 5 rebuild, including:
- 4 curves at **230 m radius**, below SP:84's 250 m absolute minimum. The curve report cites the two-lane SP:73 table.
- 9 curves designed at 80 km/h **outside every 80 km/h section listed in Schedule D**.
- **89 broken spreadsheet cells (`#REF!`)** across 43 BOQ lines.
- The cost estimate's **TCS sheet does not match the TCS schedule** (72 segments uncovered).
- 23 Schedule B structures not found on the drawings, or shown there as a different type (e.g. culvert vs MNB at 119+192).
- Four separate reports/appendices not supplied; plan provision, geology and wind not found in readable Main Report text.
- Eight drawing kinds not found by title. P&P sheets state plan 1:2700, profile H 1:3000 / V 1:300, and are submitted as A3 PDFs; unreadable scales remain skipped.
- Schedule D's printed deviation total (24,760 m) is 4 m more than its rows (24,756 m). Flagged by `PDF-TOTAL`.
- The Pavement Design Report proposes **BC for 75 msa with only VG-40 named**; IRC:37 Table 9.1 calls for SMA, GGRB or BC with modified bitumen above 50 msa (`PAV-SURFACE-BINDER`, orange).
- No trees, buildings or OFC/pipelines are labelled on the 83 P&P sheets, though the Main Report lists OFC in the ROW (`DRAW-FEATURES`, orange).
- Nine Main Report cost lines differ from the workbook; the deck matches the workbook within rounding.
- Utility shifting is 10.00 Cr in its supporting estimate, versus 42.3729 Cr in the recap.
- The cost estimate workbook carries **7 list sheets from another project** (chainages km 1 to 75, an ROB at 25+941 on a road with no railway crossing, junctions named on other highways) (`COST-FOREIGN-CHAINAGE`); the workbook's TCS schedule covers 34.72 of 56.23 km (`LEN-CE`).
- Priced forest/private areas and workbook junction counts differ from the Main Report. Cement and bitumen
  material quantities were not found; stated steel work-item quantities do not establish a package-wide total.

## Layout

```
src/dpr_ingest/
  parsers/        part 1: PDF tables, drawing labels, Excel, text, PPTX/KMZ
  verify.py       re-checks every value at its source
  store.py        facts + sources + rule-ready tables (SQLite)
  link.py         matches the same item across documents
  agent/          re-read tickets (exception agent)
  rules/          part 2: rule model, catalogue.yaml, checks, engine, reviews, export, app DB
  web/            dashboard (FastAPI + Jinja, offline, no CDN)
  viewer/         click-to-source page renderer
docs/superpowers/ design specs and build plans
```

## Known limits

- Tested on one package (NH-753B). Other layouts may need parser rules.
- The SP:23 minimum vertical-curve length table is a scanned image; that rule ships switched off until confirmed.
- Picture pages and prose values need the Gemini key.
- No login or approval workflow: the officer's name is recorded on every decision and rule change.
- Accuracy figures need the hand-labelled test set (`uv run python -m dpr_ingest gold-template`).
