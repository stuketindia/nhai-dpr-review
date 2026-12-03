---
title: "DPR Review — technical documentation"
subtitle: "Architecture, validation logic, accuracy, limitations, further development"
date: "December 2026"
---

# 1. Architecture

```
 DPR package (PDF, PPTX, XLSX, KMZ)
        │
 ① Inventory ─ classify each file by title and content (Main Report, Schedules A–D,
        │      P&P, TCS, curve report, cost workbook, PATSC deck, KMZ ...)
 ② Parsers ── one per document type; every value comes out as a Fact with its Source
        │      (page + box, slide + table cell, sheet + cell, KML placemark);
        │      computer vision finds the signs drawn on the road furniture sheets
 ③ Verify ─── each value is re-opened and re-found at its source; derived values are
        │      verified only if all their inputs are; failures are never stored
 ④ Store ──── SQLite per DPR: facts, sources, text chunks (FTS5), cross-document links,
        │      flat rule-ready tables
 ⑤ Link ───── the same structure / curve / cost line / length / land figure matched
        │      across documents
 ⑥ Rules ──── 357 checks from an editable, versioned YAML catalogue; every rule reports
        │      an outcome (green / orange / red) and its findings with evidence
 ⑦ AI layer ─ judgement checks, a naming-recovery agent and the officer assistant,
        │      all bounded by code-side quote verification
 ⑧ Dashboard  officer review (accept / edit / reject), rule editing, search, assistant,
               exports (.docx observation letter, .xlsx findings register)
```

**Technology:**
- Python 3.13, PyMuPDF (PDF text, boxes, rendering), python-pptx, openpyxl;
- SQLite with FTS5;
- FastAPI with server-rendered Jinja pages, which needs no internet or CDN;
- Google Gemini (optional), behind a small `LLM` interface so that an on-premises model can replace it.

**Runtime.** On a laptop, the 15-file, 650-page NH-753B package is read, verified, linked and checked in about 6 minutes. Parsed output is cached per file.

# 2. Validation logic

## 2.1 Facts and their sources

Every extracted value is a **Fact** with these fields:
- record type, record key and field;
- the raw text as printed, and the normalised value;
- its **Source**: file, page and bounding box, or slide and table cell, or sheet and cell, or KML placemark;
- the method used (table parse, regex, Excel cell, Excel formula, derived, AI);
- its verification status.

**Re-verification (`verify.py`)** re-opens the source and checks that the raw text is really there:
- **PDF:** words mostly inside the box; a near miss is `needs_check`.
- **Excel:** the cell value matches.
- **PPTX:** the table cell or text box contains the value.
- **KML:** the cited placemark carries that name.

It also applies plausibility limits: chainages must lie inside the DPR's own stated project limits, and speeds and radii must be in a sane range. A derived value is verified only when every input it was computed from is verified.

## 2.2 Rules

Each rule has a check type, a severity, a category, the clause it rests on (with source link and page), a suggested fix and a message template. The check types are:

| Check type | What it does | Example |
|---|---|---|
| threshold | a value against a limit, with conditions | curve radius ≥ 250 m (IRC:SP:84 Table 2.6) |
| match | linked values in two documents must agree | Schedule B structure vs P&P drawing; Main Report cost line vs workbook recap |
| presence | an item in one document must appear in another | each Schedule B structure on the drawings |
| within_range | chainages inside listed sections or the project limits | workbook list rows inside km 116.67–172.90 |
| formula | arithmetic recomputed | BOQ qty × rate = amount; MSA year by year (IRC:37 eq. 4.5) |
| in_set, invalid_value | value among a reference set; broken cells | `#REF!` in the BOQ |
| required_document, required_item | a document or statement is present | reports listed in the TOR; "90 % reliability" (IRC:37 cl. 12.3) |
| ai | a judgement question, answered from quoted passages | is an overlay designed per homogeneous section? |
| manual | listed so the officer sees it, not automated yet | the type, size and placement of road signs |

**Every rule reports an outcome, every run:**
- **green:** checked fully.
- **orange:** checked in part (with counts of what was skipped and why), or a judgement.
- **red:** not checked (document missing, read but nothing of this kind, layout not recognised, rule switched off, or manual).

Nothing passes silently.

**No invented standards.** A limit must quote a clause from `references/` (the IRC codes, the TOR, the Works Manual, the RFP checklist). If it cannot be confirmed, the rule ships switched off with "limits to confirm".

**Editable without code.** On the Rules screen, an officer can change a limit, switch a rule off or add a rule. Each change asks for a reason, is versioned, and can be previewed (for example "4 findings → 0") before it is saved.

## 2.3 Technical schedule validation and cross-document consistency

The links built in step ⑤ make these checks possible:
- **Schedule B structures vs drawings:** type, chainage, span and width.
- **Schedule C facilities vs road furniture drawings.**
- **Schedule D deviations vs the geometry findings.** A covered finding becomes Advisory, with the deviation cited.
- **TCS schedule vs TCS drawings vs cost workbook.**
- **Structure and junction counts** across the Main Report, PATSC, Schedules B and C, drawings and workbook.
- **Project length and limits** across every document.
- **Land figures and cost lines** across the Main Report, PATSC and workbook.
- **Pavement layers** across the Pavement Design Report, the TCS drawings and the BOQ measurement sheets.

## 2.4 The AI layer, and how it is kept honest

**AI checks** (157 checklist items that need judgement):
- Code picks the passages, ranked by keywords, from the documents the rule names.
- The model must answer yes / partly / no / not found, with quotes.
- A quote is kept only if it is found **visible** on the cited PDF page. Hidden, white or tiny text is rejected by rendering the page. On a slide, the quote must be in the slide's visible text.
- An answer with no surviving quote becomes "unsupported". AI results are capped at orange.

**Recovery agent:** when a DPR names a sheet or column differently, the AI proposes which of the document's own labels plays the role. The parser re-reads with it, and the result stays orange until an officer approves the name.

**Officer assistant:**
- One chat. A question may be tagged to a document, a group of checks, a check or a finding.
- Retrieval mixes FTS passages, verified facts and findings, inside a fenced data block.
- Every sentence must cite `[P#]`, `[F#]` or `[X#]`. Passage quotes are verified as above; fact and finding ids must be ones code supplied.
- Unconfirmed citations are removed; with none left, the answer is "not found in the documents".

## 2.5 Review and output

The officer accepts, edits or rejects each finding, and the decision is kept against the evidence. If the evidence changes in a later run, the decision is flagged for a second look. The **observation letter** lists accepted findings by severity, each with references, requirement and suggested action. The **findings register** lists every finding and every check's outcome.

## 2.6 Computer vision on the drawings

A road furniture drawing draws its signs as coloured shapes over a satellite photo. The text layer has the chainages and labels, but no word says "chevron". `parsers/symbols.py` reads the shapes. It uses numpy only, needs no AI key and runs offline.

1. **Clean render.** Each sheet is copied, its raster images (the photo) are removed, and the vector drawing is rendered at 150 dpi.
2. **Colour masks and components.** Yellow, red and black masks are made, and 8-connected components are found with a run-length union-find. Yellow parts within 1.45 pt are joined, so a chevron's two yellow halves form one board.
3. **Shape measures that ignore rotation.** Signs are drawn turned to follow the road, so each kind is told apart by a measure that does not change with rotation:

   | Kind | How it is told apart |
   |---|---|
   | Chevron | elongation (from the pixel covariance) 1.3 to 1.8, at least 18 % black |
   | Hazard marker | elongation 3 or more |
   | Red-bordered triangle | the outline's distance from its centre, taken in 72 directions, has 3 peaks |
   | Red-ringed circle | that distance is the same all round |

   All sizes are physical sizes in points, so the measures hold at any resolution. Anything else of sign size is counted as **unclassified**, never guessed.
4. **Read twice.** A sign is kept only if the same kind is found at the same place in a second render at 200 dpi.
5. **Counted once.** Neighbouring sheets overlap at their ends. Each sign's chainage is projected from the two nearest 100 m chainage labels, and the sign counts only on the sheet whose title range ("125+000 to 126+000") holds it.
6. **Verified at source.** The verifier re-opens the PDF, renders the page afresh, and must find a sign of the cited kind inside the cited box. A sign cited on an empty area, or as the wrong kind, fails and is never stored (both are tested).
7. **Checked against the cost.** The counts are compared with the totals of the workbook's sign schedule (`SIGN-DRAWN-PRICED`, orange: the officer judges what each schedule section includes).

**On the sample:** 58 sheets were read in parallel.

| What was measured | Result |
|---|---|
| Signs kept after both reads | 1,992 |
| Counted once on their own sheets | 770 chevrons, 311 hazard markers, 338 triangles, 170 rings, plus 191 unclassified |
| Hand check of one sheet (km 125–126) | all 29 chevrons, 3 triangles, 3 hazard markers and 4 speed rings found are real; the misses are chevrons touching a hazard bar, a triangle touching red text, and a sign cut by the sheet frame |

# 3. Performance and accuracy assessment (NH-753B sample)

| Measure | Result |
|---|---|
| Package read | 15 files, 650 pages: 11 PDFs, 1 PPTX, 2 XLSX, 1 KMZ |
| Values extracted | 28,179 across 54 record types |
| Re-found at the cited source (verified) | 27,682 (98.2 %) |
| Flagged for checking (near miss or outside the project limits) | 497 (1.8 %); for example rows of workbook sheets from another project |
| Values stored after failing re-verification | 0 (by design) |
| Cross-document links | 1,029 |
| Checks run | 357 rules: 354 enabled (of which 157 AI and 13 manual), 3 switched off (limits to confirm) |
| Findings | 324: 48 Critical, 138 Major, 34 Minor, 104 Advisory; confidence 137 green, 143 orange, 44 red (notices of pages that are pictures) |
| Automated tests | over 600 tests, most on the real sample with values checked by hand |
| Processing time | about 6 minutes on a laptop |

**Findings checked by hand against the source documents** (development team, during build):

| Rule | Checked | Confirmed |
|---|---|---|
| GEO-R-ABS: curve radius below absolute minimum | 4 | 4 (230 m in the curve report and on the P&P) |
| COST-FOREIGN-CHAINAGE: workbook sheets from another project | 7 sheets | 7 |
| COST-MR-WORKBOOK: Main Report vs workbook | 9 lines | 9 |
| COST-SUBEST-MATCH: utility sheet vs recap | 1 | 1 (₹10 Cr vs ₹42.37 Cr) |
| LAND-WORKBOOK-MR: forest areas priced vs stated | 2 | 2 |
| COST-ABSTRACT: line vs its own label | 3 | 3 (e.g. "(A+ii+iii+iv)" printed as (B)+ii+iii+iv) |
| LEN-CE: workbook TCS schedule length | 1 | 1 (34.723 of 56.23 km) |
| PAV-SURFACE-BINDER: BC above 50 msa without modified binder | 1 | 1 |
| SUM-FEATURES-CE: structure counts per workbook sheet | 5 | 5 |
| DRAW-FEATURES: features not labelled on the P&P | 3 | 3 (orange: drawn symbols are not read) |
| BOQ-INVALID: broken spreadsheet cells | 44 lines | 44 (each cell re-read) |
| SIGN-DRAWN-PRICED: chevrons found by computer vision on one sheet | 29 | 29 (3 more chevrons touching a neighbour left unclassified) |

**False positives found during development, and fixed before release:**
- A toll plaza's proposed "ADMIN BUILDING" was counted as a surveyed building.
- The Main Report's traffic "homogeneous sections" were taken for pavement ones.
- A junction total read from another project's sheet was compared with the Main Report.
- KMZ chainage-label offsets of ±15 m would have raised 128 findings, so that rule ships switched off with limits to confirm.

These cases are now covered by tests.

**How an expert audit is run.** `python -m dpr_ingest gold-template` writes a labelling sheet of the findings. When an engineer has marked each finding right or wrong, `python -m dpr_ingest score` reports precision per rule. This is the planned next step with NHAI's domain experts.

# 4. Limitations

- **AI is not yet run.** The AI checks (157) and the assistant's written answers have not been run against a live model on this sample. Without a key they report "not run" (red), or the assistant lists sources only.
- **Drawings are read as text, and their signs by computer vision.** Labels, legends and title blocks are read as text. On the road furniture drawings, four kinds of sign are recognised by shape and colour (chevron, hazard marker, red-bordered triangle, red-ringed circle). Which warning or which speed a sign shows, markings, hatching and GAD geometry are not read yet. Signs touching a neighbour (a chevron against a hazard bar) are left unclassified, so drawn counts are a floor.
- **References not held locally.** IRC:5, IRC:58, IRC:78, IRC:SP:84 width tables and the EIA Notification are not in the local references. Limits from them are left to the AI and the officer, or ship switched off.
- **Missing volumes.** Survey, geotechnical, hydrology, EIA/RAP and land acquisition volumes are not in the sample package. Checks that need them report "not found".
- **Slide text.** Text coloured like the slide background is not detected without rendering the slide.
- **Assistant search.** It is keyword-based; paraphrases are matched less well than with embeddings.

# 5. Further development

1. **Live AI run and expert audit.** Run the AI layer with a key, then have engineers score the findings with the gold template.
2. **More computer vision on drawings.** Read the pictogram inside each sign, markings, GAD dimensions and hatching; place each sign by chainage against the sign schedule's locations; compare drawn structures with Schedule B geometrically.
3. **Reference library.** Add the remaining IRC codes and MoRTH circulars, each limit tied to its clause and edition, with a register of changes as circulars are revised.
4. **Meaning-based search for the assistant.** Embeddings on an on-premises model, so that no data leaves NHAI.
5. **Scale.** One SQLite store per DPR and stateless workers, so many DPRs run in parallel. Rules and the naming vocabulary are shared and versioned across projects.
6. **Integration.** Export observations to NHAI's DPR tracking and file systems, and keep the officer's decisions as a record across submissions (R0, R1, R2) of the same DPR.
