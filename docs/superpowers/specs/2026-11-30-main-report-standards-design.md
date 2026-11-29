# Main Report design standards

**Date:** 30 Nov 2026. **Asked by the user:** "start with main report standard then next one by one".

## What the NH-753B Main Report states (and doesn't)

- **Design speed:**
  - "Design Speed 80-100 kmph" in the project features table (p. 26);
  - "design speed of at least 80 kmph" (pp. 27 and 57).
- **Pavement (§6.4):**
  - design life 20 years and design traffic 75 MSA, as text;
  - Table 6-6: BC 40, DBM 50, reinforced WMM 250, GSB 200 mm for the main carriageway.
- **Codes cited with editions:** IRC:37-2018, IRC:SP:84-2019, IRC:108-2015, IRC:SP:19-2020, IRC:SP:59-2019, IRC:SP:30-2019.
- **No cross-section widths** are stated, so DS-WIDTHS stays manual. The TCS drawings are already checked against SP:84 by TCS-CW and TCS-PS.
- **Structure counts by type (Table 6-8):** not compared with Schedule B in this batch. Our Schedule B type reading lumps minor bridges with culverts (2 MNB read against 30 reported), so a count comparison would produce false findings. It waits for a better type mapping.

## Built

1. **Main Report parameters** (`design_param`, one record per parameter):
   - `design_speed_min_kmph` / `design_speed_max_kmph`, from "design speed (of) (at least) A(–B) km/h|kmph" (the lowest minimum and the highest maximum found);
   - `design_life_years` and `design_traffic_msa`, from the pavement design text;
   - `layer_bc_mm` / `layer_dbm_mm` / `layer_wmm_mm` / `layer_gsb_mm`, from the first table that has BC/DBM/WMM/GSB rows under a "Main Carriageway" column.

   The Pavement Design Report's crust table now also gives the layers. Design parameters get one record key per parameter, so they can be linked across documents.
2. **Code citations** (`code_citation`: code, edition), from the Main Report, the Pavement Design Report and the Traffic Survey Report text. "IRC:SP:84-2019" becomes code `IRC:SP:84`, edition 2019.
3. **Design-parameter links.** The same parameter in two documents is linked (link type `design_param`), so `match` can compare them.
4. **`limit_from` for threshold rules.** The limit can be a value the DPR itself declares (`{param, doc}` in `design_params`). If the DPR doesn't declare it, the rule produces no findings and its outcome is red: "the DPR states no ...".

## Rules

| Rule | Check | Severity |
|---|---|---|
| DS-SPEED (was manual) | every horizontal curve's design speed ≥ the Main Report's stated minimum design speed | Major |
| DS-PAV-MATCH (new) | Main Report pavement values = Pavement Design Report values (`match` on `design_param` links) | Major |
| DS-CODES (was manual) | cited edition ≥ the edition this tool's rules are based on, for codes it has read: IRC:37 2018, IRC:SP:84 2019. Other codes don't apply (`missing_ok`); officers can add codes to the map | Advisory |

## Generality and limits

- The phrases matched ("design speed … km/h", "design life", "MSA", BC/DBM/WMM/GSB rows) are standard IRC vocabulary, not one consultant's.
- Where a DPR words them differently, the rule turns red with the reason. It is never a silent pass.
- DS-CODES checks editions only for codes whose text the tool has read. It does not claim to know every current edition.

## Road furniture (same batch)

- **Bus shelters.** Labels that carry their own chainage ("PROP. CH.: 121+150", "PROPOSED CH:- 124+570") next to "BUS SHELTER (LHS)" or "BUS-BAY" become `facility` records (design chainage). A label with no chainage next to it gets none.
  - Facilities link across documents by kind, side (when both state it) and chainage within 50 m.
  - RF-BUS-SHELTER checks each Schedule C bus shelter against the drawings. It is orange, because Schedule C doesn't state its chainage system.
  - NH-753B: 127+740 is LHS in Schedule C but RHS on the drawing.
- **Curves.** The furniture drawings repeat the HIP curve labels. They are read with the Plan & Profile reader (keys now carry the document type, so the two never collide). XD-CURVE-RF compares them with the curve report: 98 curves, all agree.
- **Not automated, still manual:** sign types and sizes, markings, and crash barriers. They are drawn as symbols, and counting symbols from text would be guessing.
