# Batch 6: Structures, facilities and protected-area lengths

**Date:** 2 Dec 2026. **Checklist items:** K10, M8, J3/J4 (HFL stated), N9. Not done: M3, M4, J8, J9 (see the last section). Built by Claude in parallel with Codex's batch 5.

## A fix first: what a Schedule B table lists

The schedule parser took a structure's type from the last numbered section heading above its table. Schedule B p. 40 lists 19 minor bridges in a table captioned **"Minor Bridge"**, inside section "7.2.8 Reconstruction of Existing Culverts", so they were read as culverts. Likewise "B. Minor Bridges" on p. 42, and "Major Bridge" / "Canal Syphon" on p. 41.

**Rule:** a short caption line (40 characters or fewer, not a numbered heading) right above a table (within 40 pt), naming a structure type, gives the type of the table's rows. It is carried to the table's continuation. A caption naming a syphon or aqueduct marks its rows as neither culvert nor bridge.

**Effect on NH-753B (checked by eye):**
- Schedule B: 5 major bridges, 26 minor bridges and 92 box culverts. Before the fix: 2 minor bridges and 113 "culverts".
- XD-SCHB-DRAW drops from 23 to 4 findings.
- XD-SPAN finds the minor bridge at 138+830: Schedule B "2 x 5.0", drawing "2X6m".

**Column labels split into sub-columns** (width MCW | SR, footpath Left | Right) now map to separate fields instead of being joined into one unreadable value.

## Counts per document

`feature_count` records are built from each document's own structure and facility records (Schedule B, Plan & Profile, Schedule C, road furniture drawing). They are linked by kind with the counts the Main Report and the presentation state (existing `feature` links).

- **Structures:** a structure of one type repeated within 50 m in one document is counted once. Schedule B lists each major bridge in the p. 33 summary and in table 7.3.2 (one at 147+960 vs 147+970), and the existing minor bridge at 150+250 three times. Schedule B's generic "culverts" (span arrangements, separate from pipe culverts) count as box culverts.
- **Facilities:** one per row and side. Schedule C's "Bus Bays shall be provided at 07 locations" gives the count where no bus bay rows are listed.

## Protected-area lengths

`env_length` records come from the Main Report and the presentation: "N km of (the) existing / project (highway) (length) passes through X".
- The kind (eco-sensitive zone, wildlife sanctuary or national park, reserved forest, protected forest) comes from X. X ends at its first closing word (Zone, Sanctuary, Forest, Park, Area), because table rows run on into the next row's label.
- **The basis** (existing highway vs project length) **is kept**, and lengths are linked only on the same kind and basis. The deck's "15.67 km of project length passes through Eco-Sensitive Zone" is never compared with "20.54 km of existing highway".

## Rules

| Rule | Check | Severity | Confidence |
|---|---|---|---|
| SUM-FEATURES-SCHB | count per kind: Main Report = Schedule B | Major | orange |
| SUM-FEATURES-PP | Schedule B = Plan & Profile | Major | orange |
| SUM-FEATURES-SCHC | Main Report = Schedule C (facilities) | Major | orange |
| SUM-FEATURES-RF | Schedule C = road furniture drawing | Major | orange |
| ENV-LEN-MATCH | length per protected area and basis: Main Report = presentation (±0.006 km) | Major | green |
| STR-HFL-SCHB / STR-HFL-PP | an HFL with a value is stated in Schedule B / on the drawings | Major | green |

The manual rules STR-HFL and FAC-FURNITURE-QTY are narrowed to what stays manual.

## NH-753B results (checked by eye)

- **Box culverts:** Main Report 94 (p. 26; 92 on p. 57) vs Schedule B 92 vs drawings 93.
- **LVUP:** Schedule B 12 vs drawings 13.
- **Bus shelters:** Main Report 20 vs Schedule C 21 vs drawing 22.
- **Bus bays:** Schedule C 7 vs drawing 6.
- **HFL:** not stated in Schedule B or on the Plan & Profile drawings.
- **Protected-area lengths agree:** 20.54 / 9.92 / 2.76 km on the existing highway.

**Observations, not rules:**
- Schedule C's toll plaza table has no chainage ("MLFF toll system shall be implemented").
- The Main Report's existing-features table says its eco-sensitive-zone length "passes through Forest Area".

## Not done (honest limits)

- **M4 (bus bays at built-up locations):** Schedule A gives built-up stretches in existing chainage (up to km 175.1); the drawings give bus bays in design chainage. The range check cannot tell the two systems apart yet, so a rule would compare unlike numbers. The rule was built and then removed; the manual FAC-BUS-BAY says why.
- **M3 (toll plaza in Schedule C vs drawings and cost):** Schedule C states no chainage; workbook toll sheets belong to the cost batch.
- **J9 (drain lengths in the BOQ):** the workbook drain sheets belong to Codex's cost batch.
- **J8 (one drainage sheet per 5 km):** no drainage drawings are in the package, and DRAW-SET already reports that.
