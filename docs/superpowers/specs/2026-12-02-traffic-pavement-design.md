# Batch 4: Traffic surveys and pavement design

**Date:** 2 Dec 2026. **Checklist items:** C1, C5, C13, C16, G8, G11, G24. Not in this batch: C10, G14, G21 (see the last section). Built by Claude in parallel with Codex's batch 5.

## Found in NH-753B (checked by eye)

- **Traffic Survey Report (TR):**
  - Tables 4-2 / 4-4 give two classified-count (ATCC) stations: "Near Netrang Chokdi (CH. 172+300)" with "ADT is 9360 veh/day", and "Near Gangapur Chokdi (Sagbara) (Ch. 137+800)" with "ADT is 13794 veh/day".
  - Tables 4-3 / 4-5 list seven 24-hour totals per station. Netrang: 8861, 9521, 9628, 9379, 9403, 9524, 9179, whose mean is **9356.4**, not 9360. Sagbara: mean 13793.4.
  - The "Survey Date" reads "7th **January** to 14th March 2026" in Tables 4-2 / 4-4, but "7th March to 14th March, 2026" in Table 4-1.
  - Axle load: "conducted near Netrang … over a 24-hour period … on 23rd April 2026"; Table 7-1 has one location.
  - Table 7-1 VDF: "LCV 6.528, Bus 0.017, 2-Axle 2.009, 3-Axle 2.997, Multi Axle 7.294".
  - The section names are swapped against the deck: the TR calls Dediyapada–Netrang "HS-1"; the deck calls it "HS-2".
- **Pavement Design Report (PDR):**
  - Table 3-1 VDF: "LCV 0.017, Bus 6.528, …". LCV and Bus are swapped relative to the TR.
  - MSA tables: "VDF 0.02 3.84 7.29 4.50 1.50" for classes LCV | BUS/2 Axle Truck/3 Axle Truck | Multi Axle Truck | Tractor with Trailer | Tractor Without Trailer.
  - Design CBR 10%, while the 90th-percentile test CBR is 4.6%. It is explained on p. 32: a 500 mm borrow subgrade must reach "a minimum CBR of 10% … at the top of the completed subgrade".
  - Rigid design: IRC:58-2015 is cited, k-value 300 MPa/m, 28-day flexural strength 4.50 MPa, CVPD, and a design period of 30 years.
  - The cover page also names "Padhi–Dahod section of NH-113". This is an observation only, not a rule.
- **Deck slide 8:** HS-1 (GJ/MH Border – Dediapada) Total ADT 13796 veh, 18110 PCU; HS-2 (Dediapada – Netrang) 9356 veh, 6810 PCU.
- **Main Report p. 57:** "present traffic volume on the highway is 18,110 PCU/day".

## Sources quoted

- **TOR 4.9.1 (1)–(2):** classified count 3 stations, O-D at least 2, axle load 2. These numbers are "indicative only" and to be finalised with NHAI.
- **TOR 4.9.5 (1):** axle load surveys "for 2 normal days - (24 hours)".
- **RFP App. VII S2-6.1:** "Classified traffic volume counts using IHMCL data (7 day data)".
- **RFP App. VII S2-6.3:** "Projected Traffic data for 20 years".

## Records

| Record | Fields | Read from |
|---|---|---|
| `traffic_station` | station (chainage), adt_stated, days, adt_mean, adt_diff | TR text: "ADT is N veh/day" assigned to the station whose chainage precedes it; rows "dd-mm-yyyy dd-mm-yyyy 24 hrs. … total" assigned likewise. Days = distinct start dates; adt_mean is derived (inputs: the daily totals). |
| `traffic_survey_summary` | tvc_stations, tvc_days_min, axle_stations, axle_days | One per TR. Derived from the stations, the VDF table rows, and "over a N-hour period" / "for N days" next to "axle load". |
| `vdf_survey` | location, class, vdf | VDF tables (TR and PDR): a "… Damage Factor" caption, a header of class names, then a location and numbers in the same order. |
| `vdf_used` | location, class, vdf | MSA tables (TR and PDR): the numbers after "VDF", paired in order with the class names in the table's header. A class covering several types ("BUS/2 Axle Truck/3 Axle Truck") is class `combined`, with no survey counterpart, so it is not compared. |
| `base_traffic` | section, veh_day, pcu_day | Deck/report tables with "Veh/Day" and "PCU/Day" columns and a "Total" row; Main Report sentence "traffic volume … is N PCU/day". |
| `projection_span` | first_year, last_year, span_years | Derived from `pcu_year` (TR) and `msa_year` (PDR, counted from the opening year). |
| design_param `subgrade_top_cbr_pct`, `cbr_basis_excess` | — | "CBR of N% … top of the (completed) subgrade"; excess = design CBR − max(90th-percentile test CBR, required subgrade-top CBR). |
| `report_item` (PDR) | rigid_irc58, rigid_k_value, rigid_flexural, rigid_cvpd | Pattern entries in `report_items.yaml` that name `docs: [pavement_report]`. |

## New check type `in_set`

A value in table A (document A) must equal one of the values in table B (document B), within a tolerance. It is used where documents name sections differently, so no reliable link exists. The outcome is red when table B is empty.

## Rules

| Rule | Check | Severity | Confidence |
|---|---|---|---|
| TRF-ADT-ARITH | stated ADT = mean of its daily totals (±1 veh/day) | Minor | green |
| TRF-TVC-DAYS | each classified count ran ≥ 7 days (S2-6.1) | Major | green |
| TRF-TVC-STATIONS | ≥ 3 classified count stations (TOR 4.9.1) | Major | orange: indicative, agreed with NHAI |
| TRF-AXLE-STATIONS | ≥ 2 axle load stations (TOR 4.9.1) | Major | orange, same reason |
| TRF-AXLE-DAYS | axle load survey ≥ 2 days (TOR 4.9.5) | Minor | orange ("normally") |
| VDF-SURVEY-MATCH | survey VDF per class equal in TR and PDR (±0.0005) | Major | green |
| PAV-VDF-USED | VDF used in MSA = survey VDF for the same class (±0.006, values printed to 2 decimals) | Major | orange: IRC:37 allows another VDF with reasons |
| TRF-BASE-SURVEY | each deck base-year ADT equals a survey station's daily mean (±1) | Major | orange: the deck may use another average |
| TRF-BASE-PCU | Main Report base PCU equals a deck PCU (±1) | Minor | green |
| TRF-HORIZON | projection span ≥ 20 years (S2-6.3) | Major | green |
| PAV-CBR-BASIS | design CBR ≤ the larger of the 90th-percentile test CBR and the stated subgrade-top CBR | Major | orange: achieving it is a construction requirement |
| PAV-RIGID-INPUTS | PDR states IRC:58, the k-value, the flexural strength and the CVPD | Major | green |

## Not in this batch (honest limits)

- **C10 (TVU at level crossings):** NH-753B has none ("no existing or proposed railway crossing"), so there is nothing to test the parser on.
- **G14 (IRC:37 layer catalogue):** the adequacy of thicknesses needs the mechanistic (IITPAVE) analysis. The quotable minimums in IRC:37-2018 (`references/irc/`, which has a text layer) need a careful clause-by-clause reading. Left for a later batch for time, not because the source is unreadable.
- **G21 (paved shoulder layers):** the TCS drawings label one layer stack per section; telling the shoulder's stack apart needs drawing-geometry work.
- The "January vs March" survey-date typo is reported in the PR, not as a rule.
