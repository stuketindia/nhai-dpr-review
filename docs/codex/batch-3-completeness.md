# Batch 3: Completeness and project description

**Branch:** `codex/batch-3-completeness`. **Checklist items:** A3, A4, A5, B1, B4, B6, B11, V2, V3 (9).
Read `docs/codex/README.md` first. Facts marked **(seen)** were checked by eye on the NH-753B files. Everything else, you locate and confirm yourself.

## Why

An officer's first question is "is everything there?". Today the only check is `COMP-DOCS`: 11 document types present. These items go one level deeper: required reports, required chapters or statements inside the Main Report, and required drawing types and formats.

## New check type: `required_item`

Add one generic check type rather than nine one-off rules.

- **Record:** `report_item`, with fields `kind` (from a vocabulary), `name` (readable), `found` ("yes"), and the Source of the words that show it. One record per kind found per document.
- **Rule params:** `{doc: main_report, kinds: [kind, ...]}`, plus an optional `min_count`. One `Hit` for each listed kind with no `report_item` record in that document's flat table (`report_items`). Message: "{name} not found in the {doc label}".
- **Outcome:** green "looked for N items, all found / K missing" when the document was read. Red when the document is not in the package. Add a counter for the new type in `outcome.py` (`COUNTERS`), and allow it in `model.py` (`CheckType`, params validation). Follow how `required_document` is handled in each place.
- **Vocabulary:** a new file `src/dpr_ingest/report_items.yaml`. For each kind give a name, the regexes that detect it (headings, table labels, sentences) and the clause. Detection must work on any DPR, so use standard words, not NH-753B text.

## Items

### A3, A4, A5: separate reports and volumes (TOR 10.7 (1), 10.7 (3)(i)–(ii))

- **Required:** a Drainage Design Report, an Engineering Report, a sub-soil exploration (geotechnical) report as an appendix to the Design Report, and field data and design input data as a separate appendix volume.
- Quote the exact TOR wording from `references/nhai/tor.txt` (search "10.7").
- **How:**
  - Extend `inventory.py` classification and `expected_docs.yaml` with new doc types: `drainage_report`, `engineering_report`, `geotech_report`, `field_data_volume`. Detect them by file name and by title words on the first two pages.
  - Add rule `COMP-REPORTS` (`required_document`, Major) listing them.
  - Keep `COMP-DOCS` as is.
- **NH-753B (seen):** the package has only the Main Report, Traffic Survey Report and Pavement Design Report among reports. Expect all four to be missing. Before asserting it, confirm no file in `data/extracted/` is any of them.

### B1: name of work, scope, authority, plan provision (SP:19 App. 9, 1.1 (i)–(ii))

- **Kinds:** `name_of_work` (a "Consultancy Services for … DPR …" title or a "Name of work" label), `scope` (a scope sentence or section), `authority` (an executing or client authority named, e.g. NHAI/MoRTH/PWD with "authority"/"jurisdiction"/"client"), `plan_provision` (Annual Plan / Bharatmala / scheme / sanction or plan provision).
- **NH-753B (seen):**
  - Main Report p. 9 has the title and "The National Highways Authority of India (NHAI) has initiated…", plus "jurisdiction of NHAI, Project Implementation Unit (PIU), Ekta Nagar".
  - A plan-provision statement was not seen; search before concluding it is missing.

### B4: start/end chainage, villages, districts, location map (RFP S1-2.4 to 2.6)

- **Kinds:** `start_end_chainage`, `districts`, `villages` (a village list or count, e.g. the land table's "Nos. of Villages"), `location_map` (a "Key Plan" / "Location Map" / "Index Map" figure caption).
- **Extra rule `LIMITS-MATCH`** (match, Major): every document's stated design chainage range (`project_limits` facts, see `src/dpr_ingest/project_limits.py`) must be equal.
  - Turn the `project_limits` record into a flat table and link records pairwise.
  - Tolerance 0.0005 km. Chainages are printed to the metre, so any difference is real.
- **NH-753B (seen):**
  - Main Report p. 10 gives "km 118+745 … km 175+100" (existing chainage), districts Narmada and Bharuch, and on p. 13 "Key Plan of Existing Project Stretch".
  - All six documents state 116+670 to 172+900, so `LIMITS-MATCH` should be green.
  - Main Report Table 6-1 (p. 26) gives an end chainage of 172+898, not 172+900, but that is a table row, not the title range. Mention it in the PR as an observation; don't build a rule for it in this batch.

### B6: existing road description (RFP S1-2.9 to 2.13)

- **Kinds:** `existing_lanes`, `existing_pavement_type`, `existing_row`, `existing_bridges` (count of existing major/minor bridges), `level_crossings` (a statement of level crossings / ROB / RUB, including "nil" or "no railway crossing").
- **Extra arithmetic rule `EXIST-ROW-LEN`** (threshold, Minor): when the existing ROW is given as width bands with lengths, the lengths must add up to the existing length (± 0.01 km).
- **NH-753B (seen):**
  - Main Report p. 11, Table 2-2: "Existing Carriageway Two Lane with Paved Shoulders", "Existing Pavement Type Flexible Pavement", "Existing Right of way < 20 m in 13.00 km length 25-40 m in 43.35 km length", existing structures "Major Bridges = 01 Nos. … Minor Bridge = 21 Nos. … Box Culvert = 21 Nos. … Pipe Culvert = 71 Nos.".
  - 13.00 + 43.35 = 56.35 against an existing length of 56.355: equal after rounding, so green.
  - Level crossings are not stated in the Main Report. The deck slide 14 says "There is no existing or proposed railway crossing". So `level_crossings` will be missing from the Main Report, which is a correct finding. Say so in the PR.

### B11: geology and climate (RFP S2-7.4, 7.5; S4-4.6, 4.7)

- **Kinds:** `seismic_zone` (a stated zone, e.g. "Seismic Zone III"), `geology`, `rainfall`, `temperature`, `wind` (optional; Advisory).
- **NH-753B (seen):** Main Report p. 39 has "Seismology … falls in the Seismic Zone III" and "Climate … Average maximum temperature … 45º C". Check for rainfall and geology yourself.

### V2: Plan & Profile format (TOR 10.7 (3)(ix))

The TOR asks for 1:2500 horizontal and 1:250 vertical scales, about 1 km per sheet, on A2. Quote the exact text.

- **Records:** `drawing_sheet` for each P&P page: `paper` (from the page size in points: A3 = 1191 × 842, A2 = 1684 × 1191, A1 = 2384 × 1684, ± 2 %), `scale_h`, `scale_v` (from title-block text such as "SCALE H 1:2500 V:250"; look at several sheets to learn the wording, and find it by regex on the words, not by position), `from_km` / `to_km` if the sheet states them.
- **Rules:**
  - `PP-SCALE` (threshold, Minor): stated scales must equal 1:2500 and 1:250. Sheets with no readable scale are skipped, which makes the result orange.
  - `PP-PAPER` (threshold, Advisory, `confidence_cap: orange`, note "a reduced print may have been submitted").
  - `PP-KM-PER-SHEET` (threshold, Minor): a sheet must cover at most 1.1 km.
- **NH-753B (seen):** the P&P PDF has 83 pages of 1191 × 842 pt, i.e. A3. No scale text was found on page 1 (probably a cover or index sheet); look at the others.

### V3: drawing set complete (TOR 10.7 (3)(ix); SP:19 App. 9, 3)

- **Kinds of drawing:** `plan_profile`, `cross_sections_50m`, `tcs`, `culvert_gad`, `bridge_gad`, `junction_layout`, `signs_markings`, `toll_plaza_layout`, `bus_bay_layout`, `rest_area_layout`, `drainage_layout`.
- **Detection:** from file names and from drawing titles on the pages (title blocks). Use the existing doc types where they exist (`plan_profile`, `tcs_drawing`, `road_furniture`).
- **Rule:** `DRAW-SET` (`required_item` over a pseudo-document "package", Major). Make the outcome say which kinds were found and where.
- **NH-753B:**
  - Present: P&P, TCS drawings and the road furniture (signs/markings) drawing.
  - Expect missing: 50 m cross-sections, culvert and bridge GADs, junction layouts, toll plaza, bus bay, rest area and drainage layouts.
  - First check page titles inside the P&P and road furniture PDFs: a junction or bus bay layout may be inside them.

## Tests (in `tests/test_completeness.py`)

- Unit tests for the vocabulary regexes: each kind with one positive and one negative phrase.
- On the sample: assert the `report_item` kinds found in the Main Report and their pages.
- Assert the P&P paper size is A3 on NH-753B.
- Assert the scale values once you have found them.
- Synthetic: a `required_item` rule produces one hit per missing kind; `LIMITS-MATCH` flags 116.670 vs 116.700.

## Done when

- The new rules show on `tools/outcomes.py`.
- Every finding was confirmed against its page.
- The README count and checklist rows A3, A4, A5, B1, B4, B6, B11, V2, V3 are updated.
- The full suite passes.
- The PR is open using the template.
