# Batch 6: Structures, facilities, drainage and environment lengths

**Branch:** `codex/batch-6-structures-facilities`. **Checklist items:** K10, M3, M4, M8, J4, J8, J9, N9 (8).
Read `docs/codex/README.md` first. **(seen)** means checked by eye on the NH-753B files or in `out/nh753b.db`.

## K10: structure counts by type, everywhere (consistency)

- **Today:**
  - `SUM-FEATURES` compares the Main Report and deck feature counts.
  - `structures` (one row per structure) is parsed from Schedule A (existing), Schedule B (proposed) and Plan & Profile.
  - The cost workbook has the structure sheets 'Culvert', 'Bridge', 'Grade Separator', 'Major Bridge', 'Minor Bridge', 'CD Works' and 'Summary Str.'.
- **Counts in the DB (seen):**

  | Document | BOX_CULVERT | PIPE_CULVERT | CULVERT | MNB | MJB | VUP | LVUP | PUP | FOB | FLYOVER |
  |---|---|---|---|---|---|---|---|---|---|---|
  | Schedule B | – | 22 | **113** | **2** | 5 | 7 | 12 | 12 | – | – |
  | Plan & Profile | 93 | 22 | – | 26 | 5 | 7 | **13** | 12 | 2 | 2 |
  | Main Report | 94 (p. 26) / 92 (p. 57) | 22 | – | 26 | 5 | 7 | 12 | 12 | – | 2 |
  | Deck | 94 | 22 | – | 26 | **3** | 7 | 12 | **13** | – | – |

  Schedule B's "CULVERT 113" and "MNB 2" mean the **type mapping is wrong**: box culverts and most minor bridges land in a generic CULVERT bucket. This is the first thing to fix.
- **Work:**
  1. Look at how `structures.type` is assigned for Schedule B (`parsers/pdf_tables.py`, `normalize.py`, `vocab.yaml`). Read the Schedule B rows (type column wording, span arrangement) and fix the mapping: box culvert vs pipe culvert vs minor bridge, using the type words, and for unlabelled culverts the span (e.g. a total span over 6 m is a minor bridge, as per IRC:5 / SP:84 definitions; quote the clause). **Re-run every existing structure test.** `XD-SCHB-DRAW`, `XD-SPAN`, `STR-*` depend on these types, so watch their results change and explain each change in the PR.
  2. Emit per-document count records: aggregate `structures` by type into `feature_count` records (`doc_type` schedule_b / plan_profile, kind from the same vocabulary as `parsers/summary.py` `KINDS`). The existing `feature` links then connect them.
  3. Workbook: count structures from the structure sheets (one row per structure with a chainage) into `feature_count` records with `doc_type` `cost_estimate`.
  4. Rules (match, orange cap like `SUM-FEATURES`): `SUM-FEATURES-SCHB` (Main Report vs Schedule B), `SUM-FEATURES-PP` (Schedule B vs Plan & Profile), `SUM-FEATURES-BOQ` (Schedule B vs workbook).
- **Expect:** LVUP 12 vs 13 (Schedule B vs P&P) is likely real; confirm on the drawings. Box culverts after the fixed mapping should be close to 92/93/94: report exactly which.

## M3: toll plaza in Schedule C equals the drawings and the cost

- **Today:** `FAC-TOLL` is manual. Schedule C mentions the toll plaza **(seen)**, p. 1 "Toll plaza; b) Roadside furniture …"; find the toll plaza entry with its chainage and number of lanes. No toll plaza is in `facilities` yet, so extend `parse_facilities`.
- **Other sources:**
  - deck slide 15: "01 No. (140+940 – Toll Plaza/MLFF …)";
  - deck slide 24: "proposed at design chainage 140+940";
  - the workbook's 'Abs-Toll' / 'Mes-Toll' (lanes, length);
  - the P&P (a toll plaza label near 140+940?).
- **Records:** `facility` kind `toll_plaza` with `ch_km` and `lanes` from each source.
- **Rules:**
  - `FAC-TOLL-CH` (match on chainage, ± 0.05 km, Major) across Schedule C ↔ deck ↔ P&P.
  - `FAC-TOLL-LANES` (match, Minor) Schedule C ↔ workbook.
  - Delete or narrow manual `FAC-TOLL`.
- **Note:** MLFF (multi-lane free flow) has no booths. If the workbook gives no lane count, the lanes rule is orange "not stated", not a failure.

## M4: bus bays and shelters at built-up locations (TOR 4.12.13, 4.13.1 (5)(b))

- `listed_sections` holds the built-up stretches from Schedule A (kind `built_up`, from_km/to_km). `facilities` holds bus bays and shelters from Schedule C and the road furniture drawing.
- **Rule `FAC-BUSBAY-BUILTUP`** (within_range, Minor, `confidence_cap: orange`, note "a bus bay may serve a village outside a listed built-up stretch"): each bus bay must lie in or within 0.5 km of a built-up stretch. Copy `BUILTUP-LISTED`.
- The reverse rule `BUILTUP-HAS-BUSBAY` (each built-up stretch over 1 km has a bus bay) is an Advisory with an orange cap. Only add it if the TOR text supports it; quote it.
- Narrow the manual `FAC-BUS-BAY`.

## M8: facility counts equal across Schedule C, Main Report, deck and BOQ

- **Counts (seen):**

  | | Bus bays | Bus shelters | Truck lay-byes |
  |---|---|---|---|
  | Main Report and deck | 7 | 20 | 2 |
  | Schedule C (facilities table) | **none parsed** | 21 | 2 |
  | Road furniture drawing | 6 | 22 | – |

  Check that Schedule C really lists no bus bays (it may: then fix the parser).
- **Work:**
  - Aggregate `facilities` into `feature_count` records per document (`doc_type` schedule_c / road_furniture).
  - Workbook: 'Abs-Bus Bay' (count of bus bays).
  - Rules: `SUM-FEATURES-SCHC` (Main Report vs Schedule C), `SUM-FEATURES-RF` (Schedule C vs road furniture), orange cap.
  - Narrow `FAC-FURNITURE-QTY`.
- **Expect:** shelters 20/21/22 and bus bays 7/6 differ; confirm each on the page.

## J4: bridge clearance above HFL (IRC:5; SP:84)

- **NH-753B (seen):** "HFL" appears in **none** of Schedule B, Schedule C or the P&P text. The Main Report text has none either.
- **Rule `STR-HFL-STATED`** (Major): each major and minor bridge must have an HFL stated, in Schedule B, the P&P or a bridge GAD. Every bridge without one is a finding ("HFL not stated for the minor bridge at km X"). Keep it as one grouped finding if there are 26 + 5; check how `engine._groups` groups hits.
- Keep the clearance arithmetic (soffit − HFL ≥ freeboard) for when HFL is present. IRC:5's freeboard table is **not** in `references/`, so ship that part `enabled: false` with "limits to confirm: IRC:5 cl. 106 freeboard table".
- Replace manual `STR-HFL` with these two.

## J8: one drainage drawing sheet per 5 km (TOR 4.12.1 (xi), 4.12.7 (3))

- Depends on batch 3's drawing-kind detection (`drainage_layout`). The rule `DRAIN-SHEETS`: number of drainage layout sheets ≥ ceil(design length / 5). The length comes from `project_lengths` (design) or the `project_limits` range.
- **NH-753B:** no drainage layout drawings are in the package, so the outcome is red "not in the package", with a finding from batch 3's `DRAW-SET`. Do not double-report: this rule is "not checked" when there are no drainage drawings.

## J9: drain lengths in the BOQ equal the drainage layout / deck

- **Sources:**
  - deck slide 34 (Normative costs) **(seen)**: "M Lined Covered Drain … Length in meter Rmt 44573 … 31.63 Cr";
  - the workbook's 'Abs-Drain' / 'Mes-Drain' (total drain length, by type);
  - Schedule B's drain chainage list (Schedule B p. 2 mentions drains; find its drain table with lengths or chainage ranges and sum them, both sides).
- **Records:** `drain_length` (`doc_type`, drain type, `length_m`).
- **Rule `DRAIN-LEN-MATCH`** (match, Major, tolerance 1 % for rounding of chainage-based sums, stated in the spec).
- **Careful:** "both sides" doubling. A Schedule B range "km 120.0–121.0 BHS" is 2,000 m of drain. Read the side column.

## N9: eco-sensitive zone, wildlife sanctuary and forest lengths stated consistently

- **Sources (seen):**
  - Main Report p. 41 "approx. 20.54 km of existing highway passes through the Eco-sensitive Zone";
  - deck slide 39 "20.54 km of the existing highway length passes through Eco-Sensitive Zone (ESZ)", "9.92 km of the existing highway length passes through Reserved Forest", "2.76 km … Wildlife Sanctuary";
  - deck slide 13 "approx. 15.67 km of project length passes through Eco-Sensitive Zone".
- **Records:** `env_length` (kind esz / wildlife_sanctuary / reserved_forest / protected_forest, basis existing / proposed, `length_km`). The **basis** comes from the words ("existing highway length" vs "project length" / "proposed alignment"). If the basis is unclear, skip the statement.
- **Rule `ENV-LEN-MATCH`** (match on the same kind **and** same basis, ± 0.01 km, Major). 20.54 (existing) and 15.67 (project) must **not** be compared, because they are different bases. Say so in the spec.
- **Plausibility (Advisory, orange):** the proposed ESZ length should not exceed the existing one by more than the realignment length. Skip this unless it is easy and clearly correct.

## Tests (`tests/test_structures_facilities.py`)

- Schedule B type counts after the mapping fix, with exact numbers confirmed on the pages.
- Toll plaza records with chainage 140.940 from each source.
- Facility counts per document.
- Drain length records.
- env_length records with their basis.
- Synthetic tests for each rule. In particular, `ENV-LEN-MATCH` must not compare different bases.

## Done when

- The type mapping fix is explained, with the before/after results of the existing structure rules.
- Every finding is confirmed on its page.
- Manual rules are replaced or narrowed.
- The README and checklist are updated (K10, M3, M4, M8, J4, J8, J9, N9).
- The full suite passes and the PR uses the template.
