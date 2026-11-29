# Pavement and traffic checks

**Date:** 30 Nov 2026. **Asked by the user:** automate "Pavement + traffic" next (they were red manual checks).

**Sources read:** IRC:37-2018 (`references/irc/irc.gov.in.037.2019.pdf`), IRC:64-1990 and IRC:108-1996, all from law.resource.org.

## What the reports contain (NH-753B)

- **The MSA table.** Year by year, it gives traffic per commercial class, the MSA per class, the total MSA and the cumulative MSA. Its parameters, printed above the table, are VDF per class, LDF 0.75 and a directional factor ("Traffic 0.5").
  - Traffic report Table 8-1: Sagbara, 2026–2058.
  - Pavement report Table 5-1: Ch. 137+800 (near Sagbara), 2026–2048.
  - The printed column headers do not line up with the numbers. Columns are therefore taken by count: n = number of VDFs, giving n traffic columns, n MSA columns, then total and cumulative.
- **The PCU projection** (traffic report Table 8-2): class PCUs per year and "Total PCU per Day".
- **Pavement report text and tables:**
  - design life 20 years (flexible pavement);
  - flexible crust for the main carriageway: design CBR 10%, design traffic 75 MSA, BC 40 / DBM 50 / reinforced WMM 250 / GSB 200;
  - 90th-percentile CBR of the existing soil: 4.60%, computed in Annexure IV from the listed test results.

## Records

| Record | Fields |
|---|---|
| `msa_year` | year, location, traffic and MSA per class, total, cumulative. Derived: `msa_diff` (largest gap between a printed class MSA and traffic × VDF × LDF × dir × 365 / 10⁶), `total_diff` (Σ class MSA vs total), `cum_diff` (previous cumulative + total vs cumulative; the first cumulative year compares with its own total) |
| `msa_param` | per table: ldf, dir_factor, the VDFs, opening_year (first year with a cumulative), `growth_min_pct` (lowest per-class compound growth from the first to the last year, classes with at least 20 vehicles in the first year) |
| `pcu_year` | year, location, total_pcu, `sum_diff` (Σ classes vs total) |
| `design_param` (existing table) | `design_life_years`, `design_traffic_msa`, `design_cbr_pct`, `p90_cbr_reported`, `p90_cbr_computed` (interpolated where "% equal to or greater" crosses 90, the same method as the report), `required_msa` (cumulative at opening year + life − 1), `msa_margin` (= adopted − required) |

Every derived value cites its inputs, so it is only as verified as they are.

## Rules

| Rule | Check | Severity | Source |
|---|---|---|---|
| TRF-MSA-YEAR | `msa_diff` ≤ 0.006 (the printed values have 2 decimals) | Major | IRC:37 cl. 4.6.1 equation 4.5, done per year |
| TRF-MSA-TOTAL | `total_diff` ≤ 0.026 | Major | arithmetic |
| TRF-MSA-CUM | `cum_diff` ≤ 0.011 | Major | arithmetic |
| PAV-LDF | ldf ≥ 0.75 | Major | IRC:37 cl. 4.5.1.5 (dual two-lane; an officer edits it for six-lane: 0.60) |
| PAV-GROWTH-MIN | `growth_min_pct` ≥ 4.95 | Major | IRC:37 cl. 4.2.2 |
| PAV-PERIOD (was manual) | `design_life_years` ≥ 20 | Major | IRC:37 cl. 4.3.1 |
| PAV-MSA (was manual) | `msa_margin` ≥ 0 | Critical | IRC:37 cl. 4.3.1 and 4.6.1 |
| PAV-CBR-P90 | \|`p90_cbr_computed` − `p90_cbr_reported`\| ≤ 0.2 | Minor, orange (the report uses a graphical method) | IRC:37 cl. 6.2.2 |
| TRF-PCU-TOTAL | `sum_diff` ≤ 1 | Minor | arithmetic |
| TRF-CAPACITY (was manual) | total_pcu ≤ 40,000, one finding naming the first year it is exceeded | Advisory, orange | IRC:64-1990 cl. 11.2 (four-lane divided with paved shoulders, LOS B; the code calls the value tentative) |

**Still manual:**
- PAV-CBR: borrow-soil tests support the 10% design CBR.
- PAV-LAYERS: layers vs the TCS drawings and the BOQ.
- TRF-SURVEY: IRC:108 cl. 2.2 describes 7-day counts as practice, not a limit.
- TRF-GROWTH: justification of the rates.
- Rigid pavement design (IRC:58) is not covered.

## Generality

- Tables are found by what they contain, not by page:
  - an MSA table has a header with "Year" and "MSA" and a VDF/LDF line above it;
  - a PCU table has a header with "Year" and "PCU".
- Parameters carry over to continuation pages with the same header.
- A row whose number of values doesn't match 2n+1 or 2n+2 is skipped, never guessed. The outcome layer then shows the check as orange or red with the count.
