# Batch 4: Traffic surveys and pavement design

**Branch:** `codex/batch-4-traffic-pavement`. **Checklist items:** C1, C5, C10, C13, C16, G8, G11, G14, G21, G24 (10).
Read `docs/codex/README.md` first. **(seen)** means checked by eye on the NH-753B files.

Before starting, quote the exact TOR text for every minimum you use, from `references/nhai/tor.txt`: search "4.9.1", "4.9.2", "4.9.5". The checklist summarises them as:
- classified counts: at least 3 stations, 7 days continuous, direction-wise;
- axle-load survey: at least 2 stations.

Use the TOR wording, not this summary, if they differ.

## C1: classified traffic volume counts (TOR 4.9.1, 4.9.2 (4))

- **Records:** `traffic_survey`, with fields:
  - `kind`: tvc (classified volume count), axle_load, od, tmc
  - `station`, `chainage_km`
  - `days` (or `hours`)
  - `date_from`, `date_to`

  One record per station and survey kind, from the Traffic Survey Report: its location tables and methodology text.
- **Rules:**
  - `TRF-TVC-STATIONS`: number of TVC stations ≥ 3. This is a count over records, so either derive a per-document summary record `traffic_survey_summary` with `tvc_stations`, `axle_stations`, `tvc_days_min`, or add a small aggregate check type. Prefer the summary record; it keeps check types simple.
  - `TRF-TVC-DAYS`: each TVC ran ≥ 7 days.
  - `TRF-AXLE-STATIONS`: axle-load stations ≥ 2 (this is also the C5 count part).
  - Narrow the manual `TRF-SURVEY` to what is left (the O-D survey and homogeneous sections), or delete it if fully covered.
- **NH-753B (seen):**
  - Two TVC stations: "TVC-1 Ch. 172+300" (near Netrang Chokdi) and "TVC-2 Ch. 137+800" (near Sagbara), in the TOC and on report p. 8.
  - Deck slide 8: "conducted between 7th March to 14th March 2026", which is 7 days.
  - Axle load: one location, "conducted near Netrang … over a 24-hour period … on 23rd April 2026" (report around p. 77).
  - **Expected findings:** 2 TVC stations (< 3) and 1 axle-load station (< 2). Confirm against the TOR wording first. The TOR may scale stations with length or homogeneous sections; if it does, encode that, not a flat 3.

## C5 and G11: VDF used vs the axle-load survey (TOR 4.9.5; IRC:37-2018/2019 cl. 4.5)

- **Inputs:**
  - Traffic Survey Report Table 7-1 "Calculated Vehicle Damage Factor" **(seen)**: Location | LCV | Bus | 2-Axle | 3-Axle | Multi Axle → "Near Netrang 6.528 0.017 2.009 2.997 7.294".
  - The VDF values used in the MSA tables are already parsed: `msa_params.extra_json` → `vdf_1` … `vdf_5`, in table column order (see `parsers/pdf_traffic.py` around line 100–160). On NH-753B those are 0.02, 3.84, 7.29, 4.5, 1.5, in both the traffic and the pavement report.
- **Work:**
  - Add a `vdf_class_k` (class name) field next to each `vdf_k`, read from the MSA table's header. Parse Table 7-1 into `vdf_survey` records (class, vdf).
  - Map class names with a vocabulary: LCV, bus, 2-axle (truck), 3-axle, multi-axle (MAV). Link survey VDF ↔ used VDF by class.
- **Rule `PAV-VDF-SURVEY`** (match, Major, `confidence_cap: orange`, note "IRC:37 allows another VDF with stated reasons; check the report's justification").
- **Expect findings:** the used values do not obviously equal the survey's. Map the classes carefully before asserting, and list each class pair in the PR.
- **Plausibility (Advisory):** an LCV VDF of 6.528 is far above what an LCV can cause. Do not make a rule out of that without an IRC source. Just note it in the PR.

## C10: level crossings analysed for ROB/RUB (TVU)

- If any document lists a level crossing or ROB/RUB, a TVU figure must be stated for it. If none is listed and some document explicitly says there is none (deck slide 14 **(seen)**: "There is no existing or proposed railway crossing on the project highway"), the rule is "nothing to check", which is green.
- **Records:** `railway_crossing` (chainage, tvu) and a statement record `railway_crossing_none`.
- **Rule `TRF-TVU`** (threshold on the presence of tvu). Make the outcome green "no railway crossing: the presentation says none" when the none-statement exists. It must not be red "not found", because the absence is stated.

## C13: projection period and PCU/TVU (RFP S2-6.3 to 6.5)

- **Rule `TRF-HORIZON`:** last projected year − base year ≥ design life (20). Derive a summary record per document: from `pcu_years` / `msa_years`, plus the design life from `design_params` (`design_life_years`).
- **NH-753B (seen in DB):** traffic report PCU years 2026–2058 (32 years), so green. Pavement report MSA years 2026–2048: from opening year 2028 that is 20, so green. Use the opening year (`msa_params.opening_year`) where the projection is for MSA.

## C16: base-year traffic the same everywhere (consistency)

- **Records:** `base_traffic` (section or location, veh_per_day, pcu_per_day), from:
  - Deck slide 8 **(seen)**: HS-1 (GJ/MH Border – Dediapada) Total ADT 13796 veh, 18110 PCU; HS-2 (Dediapada – Netrang) 9356 veh, 6810 PCU.
  - Main Report p. 57 **(seen)**: "present traffic volume on the highway is 18,110 PCU/day".
  - The Traffic Survey Report's AADT/ADT tables per station, and the Pavement Design Report's base traffic.
- **Link** by homogeneous section or station name. A plain "on the highway" figure links to the highest section.
- **Rules:** `TRF-BASE-MATCH` (match, Major). Also add a row-sum check on deck traffic tables (PPTX table totals), extending the idea of `PDF-TOTAL` to PPTX tables. NH-753B sums correctly **(seen)**: 5451+1550+2212+77+53+2+7+4 = 9356 ✓.
- **Careful:** ADT (survey average) and AADT (seasonally corrected) differ legitimately. Compare like with like, using the column header words.

## G8: design CBR vs test results (IRC:37)

- `design_params` already has `design_cbr_pct` (10.0) and `p90_cbr_computed` (4.64) / `p90_cbr_reported` (4.6) from the Pavement Design Report **(seen in DB)**.
- A design CBR above the subgrade's 90th-percentile CBR is only valid if the design states an improved subgrade or select borrow-fill layer, with its own CBR from tests.
  - Search the Pavement Design Report for "improved subgrade", "select", "borrow", "500 mm" and capture that statement and the borrow-soil test CBR.
- **Rule `PAV-CBR-DESIGN`** (threshold, Major, `confidence_cap: orange`). It flags `design_cbr_pct > p90_cbr` unless a borrow/improved-subgrade CBR ≥ the design CBR is stated. In that case compare against that value instead.
- Replace or narrow the manual `PAV-CBR`.
- **Expect:** this may be a real finding (10 % used vs 4.6 % tested), or explained by borrow soil. Find out which and report it honestly.

## G14: layers vs IRC:37 for the design MSA and CBR (IRC:37 cl. 9)

- Use `references/irc/irc.gov.in.037.2019.pdf`. Encode only what you can quote with a clause or table number, e.g.:
  - the bitumen grade for the traffic level;
  - minimum bituminous layer thickness;
  - when DBM / bituminous base is required;
  - the minimum GSB / WMM thickness in the catalogue.
- **Records:** existing `design_params` layers (`layer_bc_mm` 40, `layer_dbm_mm` 50, `layer_wmm_mm` 250, `layer_gsb_mm` 200, `design_traffic_msa` 75, `design_cbr_pct` 10) and the service-road set.
- **Rules:** `PAV-IRC37-*` thresholds with `limit_by` on the MSA band. If a limit needs the IRC:37 design charts (mechanistic analysis), do **not** approximate it. Ship that part `enabled: false` with "needs IITPAVE analysis".
- **NH-753B:** BC 40 + DBM 50 = 90 mm of bituminous layers for 75 msa looks thin. Only flag it if IRC:37 gives a quotable minimum.

## G21: paved shoulders built like the main carriageway (TOR 4.12.4 (7))

- From the TCS drawings' layer callouts (`tcs_layers`, `tcs_sections`): find the layer stack drawn for the paved shoulder and for the main carriageway.
- **Rule `TCS-PS-LAYERS`:** the same layers and thicknesses.
- If the drawings show one stack for "MCW incl. paved shoulder", record that as compliant. If the shoulder stack can't be told apart, the result is orange "not shown separately".

## G24: rigid pavement as per IRC:58

- `design_params` has `rigid_layer_pqc_mm` 300, `rigid_layer_dlc_mm` 150, `rigid_design_cvpd` 3483 **(seen in DB)**.
- Full IRC:58 fatigue design can't be re-done from the report alone. Do this:
  - **(a) `PAV-RIGID-INPUTS`:** the report states the IRC:58 inputs: CVPD, the modulus of subgrade reaction k (or effective CBR), the concrete flexural strength, and the design period. Each one missing is a finding.
  - **(b)** IRC:58 is cited, in the edition the rules expect (the code-edition check `DS-CODES` already exists; extend its vocabulary if IRC:58 is missing).
  - **(c)** Mark the thickness adequacy judgement as manual.

## Tests (`tests/test_traffic_pavement.py`)

- The traffic survey records on the sample: 2 TVC stations with their chainages, and 1 axle-load location.
- VDF survey parse and the class mapping.
- Base traffic records from the deck and the Main Report.
- Design-CBR inputs.
- Synthetic tests for each new rule, including C10's "stated none" being green.

## Done when

- The rules are visible in `tools/outcomes.py` and every finding is confirmed by eye.
- Every limit is quoted with its clause.
- The README and checklist are updated (C1, C5, C10, C13, C16, G8, G11, G14, G21, G24).
- The full suite passes and the PR uses the template.
