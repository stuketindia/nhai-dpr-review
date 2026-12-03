---
title: "DPR Review: no finding without proof"
subtitle: "Concept note — NHAI Innovation Hackathon 8.0"
date: "December 2026"
---

# In one paragraph

On the sample DPR, DPR Review found a **₹32 crore question in 6 minutes**: the utility shifting sheet of the cost workbook adds up to ₹10 Cr, while the project cost carries ₹42.37 Cr. It cited both cells. In the same run it read all 650 pages and traced 28,179 values to their page or cell. It ran 357 checks and raised 324 findings for the officer, each with its evidence and the clause applied. It is not a chatbot that answers what you ask. It is an auditor that checks everything and proves each finding, and it is ready to pilot on NHAI's next DPR.

# The problem

A National Highway DPR runs to thousands of pages of reports, drawings, schedules, BOQs and cost workbooks. Review today is manual and sample-based, so its result depends on which pages the officer had time to open. Errors in quantities and costs, and inconsistencies between documents, often surface only during execution.

# What we built

**DPR Review** is a working tool that reads a whole DPR package and checks every page, cell and drawing label. It lists each problem as an observation an officer can accept, edit or reject. Each observation carries:

- the document and page (or sheet and cell) it comes from, with the value highlighted on the page;
- the code clause or TOR requirement it was checked against;
- a severity (Critical, Major, Minor or Advisory) and a suggested action;
- how sure the tool is: **green** (checked fully), **orange** (checked in part, or a judgement) or **red** (could not be checked, and why).

Every result is marked *"Machine-generated finding — for officer review"*. The tool assists the officer; it does not replace them.

# How it works

1. **Read everything.** A package of PDFs, PowerPoint, Excel and KMZ files is classified and read by document type. Values come out with their exact location: page and box, slide and cell, sheet and cell, or KML placemark.
2. **See the drawings.** Computer vision reads what is drawn, not only what is written. On the road furniture drawings, every chevron, warning triangle, hazard marker and red-ringed sign is found by its colour and shape, even when drawn turned along the road. A sign counts only if it is found again at a second resolution.
3. **Verify every value at its source.** Each value is re-opened and re-found where it was read before it is stored. A value that cannot be found again is never used.
4. **Link the documents.** The same structure, curve, cost line or length is matched across the Main Report, schedules, drawings, the PATSC deck and the cost workbook.
5. **Run the rules.** 357 checks are kept in an editable rule catalogue: geometry against IRC:SP:84 and IRC:SP:23, pavement and traffic against IRC:37 and IRC:64, the technical schedules against the drawings and reports, cost arithmetic and completeness against the TOR and RFP checklist. A rule's limits can be changed without code; every change is versioned with the officer's name and reason.
6. **AI where judgement is needed, under code control.** For items code cannot decide, such as "is the overlay designed for each homogeneous section?", an AI model answers only from passages the code chose. Its answer is kept only if its quotes are found, visible, on the cited page. AI results are never better than orange.
7. **Ask the DPR.** An assistant answers the officer's questions in one chat. A question can be tagged to a document, a group of checks, a check or a finding. Every sentence cites a passage, a verified value or a finding, and anything it cannot back is removed.
8. **Review and export.** The officer accepts, edits or rejects each finding. The tool produces the observation letter (.docx) and the full findings register (.xlsx).

# What it found on the sample DPR (NH-753B, 15 files, 650 pages)

- **Curves below the absolute minimum.** 4 curves have a 230 m radius against IRC:SP:84's 250 m absolute minimum. The curve report cites the two-lane SP:73 table.
- **Cost workbook sheets from another project.** 7 sheets carry chainages from km 1 to 75; the project runs from km 116.67 to 172.90. They include an ROB at 25+941 on a road with no railway crossing.
- **The Main Report's costs are an older version of the workbook.** 9 cost lines differ; bus bays are ₹0.79 Cr in the Main Report against ₹0.90 Cr in the workbook.
- **Utility shifting.** The workbook's utility sheet adds up to ₹10 Cr, but the recap carries ₹42.37 Cr. The forest area priced is larger than the area the reports state.
- **Pavement.** The design proposes BC at 75 msa with only VG-40 named. IRC:37 Table 9.1 calls for a modified binder above 50 msa.
- **Signs drawn but not priced.** Computer vision counts 770 chevron signs on the 58 road furniture sheets, each counted once on its own sheet. The workbook's sign schedule prices 550.
- **Spreadsheet and table errors.** 44 BOQ lines contain broken spreadsheet formulas (`#REF!`). A printed total differs from its column.
- **Technical schedules against the drawings.** Schedule B structures are missing on the drawings or shown as another type. The urban cross-section and the drawing set are checked against the TOR.

In all, the sample run produced 324 findings (48 Critical, 138 Major, 34 Minor, 104 Advisory). 27,682 of the 28,179 values read (98.2 %) were re-found at their cited source.

# Why this approach

- **Explainable by construction.** No finding exists without the values it rests on, the page they come from, and the clause applied.
- **Honest about coverage.** Every check reports what it could and could not check on this DPR. Nothing passes silently.
- **No invented standards.** Every limit quotes a clause from the IRC codes, the TOR or the checklist. Where a limit could not be confirmed from the references, the rule ships switched off.
- **Practical.** It runs on a laptop and works offline (AI is optional), and the officer's own decisions are kept with the evidence.

# Technology

Python 3.13 · PyMuPDF · python-pptx · openpyxl · SQLite (FTS5) · FastAPI + Jinja (server-rendered dashboard, no internet needed) · Google Gemini for the optional AI checks and assistant, behind an interface that can take an on-premises model instead.

# Intended application

A first-pass reviewer for NHAI's Principal and Domain Experts and Appraisal Committees. It checks a DPR in minutes, leads the officer to the pages that need attention, and gives the committee a consistent, fully referenced observation letter. New rules, new circular limits and new DPR layouts are added through the rule catalogue and the naming vocabulary, without changing code.
