---
title: "DPR Review — demonstration script"
subtitle: "About 9 minutes, live or recorded"
---

# Before you start

**Start the tool:**

```bash
uv run python -m dpr_ingest run data/extracted --db out/nh753b.db   # about 6 minutes, once
uv run python -m dpr_ingest dashboard --app-db out/demo-app.db --out out --port 8810
```

**Open** <http://localhost:8810> and enter an officer name, for example "Demo Officer, DGM (Tech)".

**For the AI checks and the assistant's written answers,** export `GEMINI_API_KEY` before the `run` command. Without the key, the AI checks show red "not run" and the assistant lists sources. Say so plainly in the demo; it shows the tool never pretends.

**Use a browser window about 1440 px wide.**

# 1. The problem (30 s, on the deck)

"A DPR is thousands of pages. Today it is checked by sampling. We check every page, every cell, every drawing label, and give the officer a referenced observation for each problem."

# 2. Upload and read (30 s): Project screen

1. Show the Project screen: one package, 15 files, 650 pages.
2. Say: "Every value we read is re-found at its page or cell before it is used. 98 % of 28,000 values were verified at source; the rest are flagged, never silently used."

# 3. The road at a glance (1 min): Overview

1. **Point at the strip map:** each mark is an open finding at its chainage, critical and major above the road, minor below.
2. **The three boxes:**
   - how many checks ran fully, partly, or could not run (and why);
   - how sure the tool is about each finding;
   - what was read.
3. **The line to say:** "Nothing is skipped silently. A check that could not run is red, with the reason."

# 4. A geometry finding with evidence (1.5 min): Findings

1. Filter rule **GEO-R-ABS**. Open the finding at **Ch. 138+600**.
2. **Show the evidence side by side:**
   - the curve report cell (J140, 230 m), highlighted;
   - the Plan & Profile sheet with the radius label, highlighted;
   - the road furniture drawing.
3. **Point at:**
   - the clause: IRC:SP:84-2019 Table 2.6, absolute minimum 250 m;
   - the note: the curve report cites the two-lane SP:73 table;
   - the confidence line: green, all 3 values verified at source.
4. **Click Accept.** Say: "The officer decides. The tool only proposes."

# 5. Technical schedule against drawings (1 min): Findings

1. Filter **XD-SCHB-DRAW**. Open **Ch. 147+960**.
2. Say: "Schedule B lists a major bridge here; the Plan & Profile shows it under a different type."
3. Show the two drawing crops and the Schedule B page.
4. Mention the other schedule cross-checks:
   - Schedule C facilities against the road furniture drawing;
   - Schedule D deviations against the geometry findings;
   - the TCS schedule against the TCS drawings and the cost workbook.

# 6. Computer vision on the drawings (45 s): Findings

1. Filter **SIGN-DRAWN-PRICED**. Open the **chevron signs** finding.
2. **Say:** "No text on these drawings says 'chevron'. The tool reads the drawing itself: it removes the satellite photo and finds every sign by its colour and shape, even drawn turned along the road."
3. **Show:**
   - the drawing evidence, with the signs it found;
   - the workbook's sign schedule cell (550), highlighted.
4. **Say:** "770 chevrons drawn on 58 sheets, each counted once on its own sheet, and each found twice at two resolutions before it counts. The schedule prices 550. Orange, because the officer judges what each schedule section includes."

# 7. Costs: the strongest story (1.5 min): Findings

1. **COST-FOREIGN-CHAINAGE:**
   - Say: "Seven sheets of the cost workbook carry chainages from km 1 to 75. This project runs from km 116.67 to 172.90."
   - Show the sheet with an ROB at 25+941, on a road with no railway crossing.
   - Say: "These sheets come from another estimate."
2. **COST-MR-WORKBOOK:**
   - Say: "The Main Report's costs are an older version of the workbook. Bus bays are ₹0.79 Cr against ₹0.90 Cr, and 9 lines differ."
3. **COST-SUBEST-MATCH:**
   - Say: "The utility shifting sheet adds up to ₹10 Cr; the recap carries ₹42.37 Cr."
4. **BOQ-INVALID:**
   - Say: "44 BOQ lines have broken spreadsheet formulas (#REF!)."

# 8. Rules the officer can change (45 s): Rules

1. **Open GEO-R-ABS:** the limit is 250 m, the clause quoted, version 1.
2. **Say:** "When a circular changes a limit, the officer edits it here, with a reason. Every change is versioned, and can be previewed before saving: '4 findings → 0'. No code."

# 9. Ask the DPR (1 min): Assistant

1. **From the utility finding,** click "Ask the assistant about this finding".
2. **Ask:** "Why does the utility shifting cost differ?"
3. **Show the answer:**
   - every sentence cites a page or cell;
   - "see source" opens it.
4. **Say:** "A citation the tool cannot find on the page is removed. If nothing is left, it says 'not found in the documents'."

# 10. The output (45 s): Export

1. **Download the observation letter (.docx).** Each accepted observation carries its page or cell reference, the requirement, the suggested action and the officer's note.
2. **Download the findings register (.xlsx):** every finding, and every check's outcome.

# 11. Close (30 s, on the deck)

"Every observation linked to its evidence and its clause. Severity on every finding. Nothing unsupported, nothing silent. It assists the officer, never replaces them. And it is ready to run on the next DPR: rules, limits and document names change without code."
