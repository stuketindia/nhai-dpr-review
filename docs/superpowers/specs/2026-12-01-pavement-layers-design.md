# Pavement layers: design vs TCS drawings vs BOQ

**Date:** 1 Dec 2026. **Asked by the user:** "Yes, continue" (next red group: pavement layers; junctions come after).

## Found in NH-753B

- **Pavement Design Report** Tables 9-1 to 9-4, one crust per road and pavement type:

  | Road and pavement | Layers (mm) |
  |---|---|
  | Main carriageway, flexible | BC 40, DBM 50, reinforced WMM 250, GSB 200 |
  | Main carriageway, rigid | PQC 300, DLC 150, GSB 200 |
  | Service road, flexible | BC 30, DBM 50, reinforced WMM 180, GSB 200 |
  | Service road, rigid | PQC 230, DLC 150, GSB 200 |

  The title above each table says main carriageway or service road; a table with PQC is rigid.
- **TCS drawings:** layer labels in text, e.g. "40 mm BC", "250 mm REINFORCED WMM", "230mm PQC", "150mm DLC".
- **Cost-estimate measurement sheets:**
  - each line is Nos × Length × Width × **Depth in m**;
  - the item description names the layer ("Bituminous Concrete Grading-II", "Construction of granular sub-base", …);
  - the sub-estimate title says the road ("Road Work - Main Carriageway (Reconstruction)", "Road Work - Service Road …").

## Records

| Record | Fields | Source |
|---|---|---|
| `design_param` | crust table values; prefix `service_` for the service road and `rigid_` for rigid tables, e.g. `layer_bc_mm` (main flexible), `service_layer_bc_mm`, `rigid_layer_pqc_mm`, `service_rigid_layer_pqc_mm` | Pavement Design Report |
| `tcs_layer` | layer, thickness_mm (one record per page and label value) | TCS drawings |
| `layer_measure` | sheet, line (the TCS code / label in the line), layer, road (main / service), `design_param` (the parameter it must equal), depth_mm | measurement sheets |

- A `layer_measure` line is kept only when its item names a layer and its sheet title names the road; other sheets (toll, junction, misc.) are skipped.
- Lines with Nos = 0 or no depth are skipped.
- GSB under rigid pavement cannot be told apart from GSB under flexible pavement in a sheet. It is compared with the flexible value (equal in NH-753B).

## Engine additions

- Threshold op `=` (breach when |value − limit| > tolerance).
- `limit_from.param` may contain `{field}` placeholders filled from the row (per-row limit). It may also be a list (any of them; only with `=`).
- When a row's parameter is not declared, the row is skipped ("no designed thickness declared"). If nothing is declared at all, the check is red.

## Rules

| Rule | Check | Severity |
|---|---|---|
| PAV-LAYERS (was manual) | each TCS layer label equals one of the designed thicknesses for that layer | Major |
| PAV-LAYERS-BOQ (new) | each measured depth equals the designed thickness for its road and pavement type (± 0.5 mm) | Major |
