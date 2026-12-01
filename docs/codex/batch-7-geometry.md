# Batch 7: Geometry, cross-section widths, deviations, length and alignment

**Branch:** `codex/batch-7-geometry`. **Checklist items:** E10, E13, E14, E17, U5, B5, D13 (7).
Read `docs/codex/README.md` first. **(seen)** means checked by eye on the NH-753B files or in `out/nh753b.db`.

**Standards caveat:** IRC:SP:84 (four-laning manual) and IRC:SP:23 (vertical curves) are **not** in `references/`. The existing rules `TCS-CW`, `TCS-PS`, `GEO-*` carry SP:84 limits in `catalogue.yaml`; reuse those values and their clauses. Any new limit you cannot quote from a source in `references/` or from an existing catalogue clause ships `enabled: false` with "limits to confirm: <clause needed>". Tell the owner in the PR which standard text would switch it on.

## E10: vertical curve minimum length (SP:23 / SP:84)

- `GEO-VC-MINLEN` exists, switched off with an empty `limit_by` map.
- Only enable it if you can quote the minimum-length-by-design-speed table from a source. Otherwise: confirm the rule still loads, and make its outcome reason say exactly which table is needed ("IRC:SP:84 Table 2.x: minimum vertical curve length for 100 and 80 km/h").
- No guessing. This item may legitimately end as "still disabled, needs SP:84".

## E13: cross-section widths in the Main Report equal the TCS drawings

- `tcs_sections` **(seen)** has per TCS type: carriageway_mm, paved_shoulder_mm, earthen_shoulder_mm (e.g. TCS-1: 7000 / 1500 / 1000; TCS-2: 7000 / 1500 / 2000).
- The Main Report states widths in its widening scheme (§6.3, around pp. 27–28) and design standards (§6.4.1, around p. 29), and shows TCS figures on pp. 59–76.
- **Work:**
  - Parse the Main Report's stated widths into `design_param` records: `carriageway_width_mm`, `paved_shoulder_width_mm`, `earthen_shoulder_width_mm`, `median_width_mm`, `service_road_width_mm`, per TCS type if the text says so.
  - Link them to `tcs_sections` by TCS code (or to all TCS types when the Main Report gives one value for the project).
- **Rule `DS-WIDTHS-MATCH`** (match, Major); delete or narrow manual `DS-WIDTHS`.
- **NH-753B:** TCS paved shoulder 1.5 m. `TCS-PS` already flags the SP:84 2.5 m minimum. See what the Main Report says the paved shoulder is, and report any mismatch exactly.

## E14: other widths vs SP:84

- **Widths:** median, earthen shoulder, ROW, service road, footpath.
- Extend the TCS drawing parser to read median width, service road width and ROW where the drawings dimension them (look at several TCS sheets; find dimensions by their labels).
- **Rules:** `TCS-MEDIAN`, `TCS-ES`, `TCS-SR`, `TCS-ROW` (threshold, with `limit_by` the TCS type or the terrain setting). Values must be quoted from SP:84; if they can't be, ship disabled (see the caveat above).

## E17 and U5: every deviation from the manual is listed in Schedule D

- **Today:** `GEO-R-DES` (radius below desirable, not listed) and `GEO-SPEED-DEV` (design speed below ruling, not listed) check this for curves. `deviations` **(seen)** holds the Schedule D rows: sr, clause, item, description.
- **Work:** for each geometric or width check that can fail, add a "deviation listed?" companion so a failure that Schedule D lists becomes "listed deviation". That means an orange finding "accepted deviation, verify approval", not a red one, and an unlisted failure stays Major. In particular:
  - gradients steeper than ruling (`GEO-GRADE-RUL`)
  - crest/sag K below requirement (`GEO-K-CREST`, `GEO-K-SAG`)
  - paved shoulder / carriageway narrower than the minimum (`TCS-PS`, `TCS-CW`)
- **Mechanism:** look at how `GEO-R-DES` uses `within_range` against `listed_sections` of the deviation kind, and how `declared_deviation` / `_apply_deviation` in `rules/engine.py` work. Reuse them; don't build a second mechanism. Deviation rows are matched to a check by clause number or item words, and by chainage range when Schedule D gives one.
- **Rule `SCHD-DEV-COVER`** (Minor): a Schedule D deviation that matches no failing check is listed as information ("deviation listed in Schedule D but the tool found no matching departure"). Orange cap: the tool may not check that item.

## B5: project length equals end − start, in every document

- **Have:**
  - `project_lengths` (design/existing length from the Main Report and deck);
  - `project_limits` facts (each document's stated design range; all six documents say 116+670 to 172+900 **(seen)**);
  - `SEC-LENGTH` (schedule section lengths vs their chainages).
- **Work:**
  - Derive a design length from each document's `project_limits` (end − start) and link it to the stated design lengths.
  - **Rule `LEN-LIMITS`** (match, Minor, ± 0.006 km).
  - Add the TCS schedule's and the workbook 'TCS Schedule' sheet's total length (the sum of segment lengths, from `tcs_segments`) as `project_length` records with `doc_type` tcs_schedule / cost_estimate (kind `design`). `LEN-*` rules then compare them; add `LEN-SCHEDULES` (match, Minor) for documents other than the Main Report and deck.
- **NH-753B (seen):**
  - 172.900 − 116.670 = 56.230, which equals the stated 56.23 ✓.
  - The Main Report Table 6-1 row gives 116+670 to **172+898**, length 56.228. Consider a `LIMITS-ROW-MATCH` observation (Advisory): a stated project-length row whose end chainage differs from the title range. Only add it if it stays general.
  - The deck's slide 1 leftover "Design Length 5.357 Km" (another project) is already a `LEN-MR-PATSC` finding. Don't suppress it.

## D13: alignment KMZ agrees with the Plan & Profile and curve data

- **KMZ (seen):** `NH-753B Alignment R11.kmz` holds one KML (`ACAD File-H16.kml`), an AutoCAD export with 569 placemarks, 9,080 LineStrings and 564 Points, mostly unnamed "Block Reference" items. There is **no labelled centreline**.
- **Work:**
  - Parse the KML safely: it is a zip of untrusted XML, so use `defusedxml` or `xml.etree` with no external entities, and cap sizes.
  - Try to identify the centreline:
    - (a) a placemark/folder named like centre line / CL / alignment;
    - (b) otherwise, the longest chain of connected LineStrings, joined end-to-end within 1 m.
  - Compute its geodesic length (WGS84; haversine is enough) and compare with the design length.
  - Optionally count the points where its heading changes (horizontal curve count) and compare with the curve report's count.
- **Rules:**
  - `KMZ-LENGTH` (match, Minor, tolerance 0.5 % because of the CAD export and the projection; state that in the spec, `confidence_cap: orange`).
  - If no centreline can be identified, the outcome is red: "the KMZ has no identifiable centreline (an AutoCAD export of N line pieces)". That is an honest and useful result.
- Store KMZ facts with a Source that gives the file and placemark index. `verify.py` has no KMZ check, so mark `method` `derived`, with the placemark ids as `inputs` if feasible, or extend `_check_source` for KMZ the way `_check_pptx_shape` was added.

## Tests (`tests/test_geometry_batch.py`)

- Main Report stated widths with exact values and pages.
- TCS widths already exist: add median/SR/ROW if parsed.
- Deviation matching on a synthetic store (listed → orange "accepted deviation", unlisted → Major).
- `LEN-LIMITS` on the sample (green).
- KMZ parsing doesn't crash and handles a bomb-sized file (a synthetic test with a capped size).
- The KMZ centreline length, if identified, within 0.5 % of 56.23 km. Assert this only if you confirmed it.

## Done when

- Disabled rules say exactly what standard text would enable them.
- The deviation mechanism is reused, not duplicated.
- Every finding is confirmed.
- The README and checklist are updated (E10, E13, E14, E17, U5, B5, D13).
- The full suite passes and the PR uses the template.
