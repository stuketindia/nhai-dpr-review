# Land, project length, toll spacing and clearances

**Date:** 1 Dec 2026. **Asked by the user:** keep automating the checklist items code can do. This batch covers checklist rows B5 (project length in every document), M2 (toll plaza spacing), P2 (land figures stated consistently), R1 (need for environmental clearance) and R6 (clearance status the same across documents).

## Found in NH-753B

- **Land:**
  - Main Report p. 27, Table 6-2: "Additional Land to be acquired (Ha.) (Approx.) 163.4213 Ha (68.222 Ha Pvt Land)".
  - Main Report p. 46: a taluka table whose Total row gives Private 70.0778, Government 129.8060, Forest 60.0315 and Total 259.9149 ha. The text below it says: "Out of 259.9149 Ha land required …, 122.6518 Ha land is already available as EROW … additional ROW required … is 137.2631 Ha (out of which 70.0778 Ha is private land)".
  - PATSC deck slide 12: the Total column gives Total Land Required 291.9575, Existing Land available 122.6518, Forest 62.9541, Private 70.0826 and Govt. 36.2690 ha.
- **Length:**
  - Main Report: "design length … is 56.228 km", "Road Length 56.228 km", "Design Length of Road = 56.23 Km", "Existing Length of Road = 56.35 Km".
  - Deck: "Total Length – 56.230 Km", "Approval Sought: … (Length-56.230 km)", "Existing Length of project Stretch, Km | 56.355 Km".
- **Toll:**
  - Deck slide 15: "Toll has been proposed 50.20 km from preceding toll".
  - Deck slide 24: the toll plaza is "proposed at design chainage 140+940"; the preceding package's toll is "proposed at design chainage 90+700"; the distance "will be 50.24 km (which is less than 60 km)".
- **Clearances:**
  - Main Report p. 45: Type of Clearance | Competent Authority | Remarks.
  - Deck slides 13–14: Particulars | Status | Clearance Required.
  - Both say forest and eco-sensitive zone clearances are needed, and wildlife and environmental clearances are not. The deck's EC row cites "a total length of 56.23 km".

## Records

| Record | Fields | Read from |
|---|---|---|
| `land_area` | kind (total, existing, additional, private, government, forest), name, area_ha | Table rows whose label names a land kind and the unit ha. With a "Total" column, that column is used; otherwise the first number after the label. A bracketed second figure such as "(68.222 Ha Pvt Land)" gives its own kind. Tables whose header names two or more land kinds and that have a "Total" row: header kinds are matched to the Total row's numbers from the right. Sentences: "N Ha land required", "N Ha land is already available / EROW", "additional ROW/land … N Ha", "N Ha is private land". |
| `project_length` | kind (design, existing), name, length_km | "design length … N km", "road length N km", "total length – N km", "approval sought … (Length-N km)", "existing length … N km". Sentences that do not say design or existing (e.g. "project corridor is approximately 56.355 km") are not read. |
| `toll_gap` | gap_km, ref_km, diff_km, toll_a_km, toll_b_km, primary | Stated gaps: "N km from preceding toll", "distance between … toll … N km". The two chainages in "toll … proposed at (design) chainage X" give a computed gap. diff_km = \|stated − reference\| − 0.005, where the reference is the computed gap, or else the document's first stated gap. One record per document is marked primary: the computed one if present, otherwise the first stated one. |
| `clearance` | kind (environment, forest, wildlife, eco_sensitive, railway, crz, archaeology), name, required (yes/no), length_km (EC row only, "length of N km") | Tables with a header cell naming "clearance". The kind comes from the row's first text cell. The answer comes from a "Clearance Required" column if present, otherwise the last cell. "not … required/needed" means no; "yes", "required", "under process", "proposal", "submitted" or "obtained" means yes; "NA" or "-" gives no record. |

PDF text values cite the number's box nearest to the keyword. Deck text-box values cite the slide and shape. Verification re-opens the deck and checks the text is in that shape. This is new, because only deck tables were checked before.

## Links

`land`, `length` and `clearance` link two records of the same kind, across documents or within one.

## Rules

| Rule | Check | Severity | Confidence |
|---|---|---|---|
| LAND-MR-PATSC | Each land figure is equal in the Main Report and the presentation (± 0.001 ha) | Major | orange: documents may count land with or without the existing ROW |
| LAND-MR | The same land figure is equal across the Main Report's own tables and text | Major | orange, same reason |
| LEN-MR-PATSC | Design and existing length are equal in the Main Report and the presentation (± 0.006 km, i.e. rounding) | Major | green |
| LEN-MR | The same, within the Main Report | Minor | green |
| TOLL-SPACING | Gap to the neighbouring toll plaza is at least 60 km (NH Fee Rules 2008, rule 8(2)) | Major | orange: the rules allow exceptions with recorded reasons, so a person judges the reason |
| TOLL-GAP-STATED | Every stated gap equals the reference gap | Minor | green |
| CLR-MR-PATSC | Whether each clearance is required is the same in the Main Report and the presentation | Major | green |
| CLR-EC | EC said not required while the stated length is over 100 km (EIA Notification 2006, item 7(f)) | Major | green; rows that state no length are counted as not checked |

## Not done (honest limits)

- **Eco-sensitive zone length:** the deck says 15.67 km of project length and the Main Report says 20.54 km of existing length. These are different bases, so they are not compared.
- **Forest to be diverted** (35.38 + 45.26 = 80.65 ha) **vs forest land to acquire** (60.03 / 62.95 ha): the Main Report says the whole existing road is protected forest, so diverted forest can exceed acquired forest. Not compared.
- **Land arithmetic inside the deck's table** (PowerPoint table totals): not checked. The Main Report's table totals are already checked by PDF-TOTAL.

## Generality

- The words used are standard DPR wording: land required/available/to be acquired, private/government/forest land, design/existing length, preceding toll, Clearance Required.
- A DPR that words these differently gets red ("nothing of this kind read"), never a silent pass.
