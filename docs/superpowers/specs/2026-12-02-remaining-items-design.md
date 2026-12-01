# Remaining doable items: judgement AI checks, IRC:37 binders, KMZ markers, level crossings, P&P features

**Date:** 2 Dec 2026. **Checklist items:** A10, C9, D10, F4, H5, H12, J5, V1, G21 (AI); G14, D13, C10, D8 (code). Not done: E14 (skipped by the user), J8, J9, A18 (see the last section). Built by Claude.

## Judgement items as AI checks (A10, C9, D10, F4, H5, H12, J5, V1, G21)

Each is an `ai` rule: a question, what "satisfied" means, the documents to search, and keywords for ranking passages. As with every AI check, an answer is kept only when its quotes are found on the cited page, and the outcome is orange at best. V1 reads the drawing text only and says an engineer must look at the sheets. G21 asks whether the reports state that the paved shoulder takes the main carriageway crust: the TCS drawings print one set of layer labels, and only the hatching shows whether they run under the shoulder.

## G14: IRC:37 binder and GSB requirements

`parsers/pavement_rules.py` reads from the Pavement Design Report:
- the surface course: a "composition for main carriageway comprises of: Bituminous Concrete (BC)" list, or a layer table row "BC Surface course 40". On NH-753B the PDF's search box for "(BC)" on p. 31 is shifted off the word, so the citation is the layer table on p. 37;
- a modified binder (PMB, CRMB, polymer/crumb rubber modified, "modified bitumen/binder") and VG40, anywhere in the report.

Derived `design_param` records, cited to these statements and to the design traffic:
- `irc37_surface_gap` = 1 when the design traffic is over 50 msa, the surface is BC/SDBC and no modified binder is stated;
- `irc37_dbm_gap` = 1 when the design traffic is 20 msa or more and neither VG40 nor a modified binder is stated.

**Rules:**

| Rule | What it checks | Clause (all in `references/irc/irc.gov.in.037.2019.pdf`) | Confidence |
|---|---|---|---|
| PAV-SURFACE-BINDER | `irc37_surface_gap` = 0 | cl. 9.1 and Table 9.1 | orange: a binder named only in the BOQ or the specifications is missed |
| PAV-DBM-VG40 | `irc37_dbm_gap` = 0 | cl. 9.1 | orange |
| PAV-GSB-MIN | every GSB thickness (main/service, flexible/rigid) is at least 150 mm | cl. 7.2.2 (ii) | green |
| PAV-RELIABILITY | the report says 90 % reliability | cl. 12.3 | `required_item`, item `irc37_reliability` |

**NH-753B:**
- PAV-SURFACE-BINDER: 75 msa, BC, only VG-40 named. This gives one orange finding.
- PAV-DBM-VG40: passes (VG-40 is stated).
- PAV-GSB-MIN: passes (200 mm everywhere).
- PAV-RELIABILITY: found ("(90% Reliability)", p. 33).

## D13: alignment KMZ chainage markers

`parsers/alignment.py` reads placemarks named like "116+700" that have a point. The KML is capped at 60 MB, and only the first `.kml` entry is read.

**Records:**
- `kmz_marker` (ch_km);
- `kmz_marker_pair` (from_km, to_km, ground_m, excess_m = ground distance − chainage difference);
- `kmz_marker_summary` (markers, first_km, last_km, ground_km = the sum of marker-to-marker distances, max_excess_m, worst_pair);
- a `project_length` "design" record = last − first label.

**Verification.** Verification is new for KMZ sources: `verify` re-reads the cited placemark (by its position in the file) and requires its name to equal the value. Before this, KMZ sources passed with nothing re-checked.

**NH-753B:**
- 564 markers, 116+670 to 172+898;
- 56.228 km by label, 56.223 km measured on the ground;
- all facts verified.

**Rules:**
- **LEN-KMZ** (match, Main Report vs alignment, ±0.006 km): passes (56.23 vs 56.228).
- **KMZ-MARKERS** (threshold on excess_m, `group_all`) ships switched off, limits to confirm. A chord can never be longer than its arc, so a positive excess means a marker is off its chainage. But on NH-753B the excess runs from −15 m to +13 m and cancels over a few markers: +6.9, +13.0 and +8.4 m at 141+500 to 141+800 are followed by −5.0, −13.4 and −8.3 m. The total over 56 km is about −3 m. These are label positions set off the centreline on curves, not mislabelled markers. No code gives a tolerance for that, and switching the rule on at 0 m would raise 128 findings that are not errors.

## C10: level crossings and TVU

`parsers/rail_crossings.py` (main report, deck, traffic report) reads two kinds of record.

**Statements that the road crosses no railway:**
- a sentence "no existing or proposed railway crossing";
- a table row labelled "Rail crossings …" whose cell is just "Nil" or "None".

"ROB = Nil" is not read as such a statement. It says no bridge is proposed, not that there is no crossing.

**Level crossings with an LC number:**
- each gives a chainage, and the TVU (train vehicle units) where one is given within 200 characters;
- `tvu_stated` is derived: 1 for a TVU or a no-crossing statement, else 0.

**Rule TRF-TVU** (threshold `tvu_stated` ≥ 1, Major, orange cap):
- cites RFP Appendix VII "Current and Projected TVU" and "Justification for need of an ROB/RUB (on basis of TVU count)";
- with no statement at all it stays red "not found";
- the 1 lakh TVU threshold for an ROB is not in `references/`, so the rule checks only that TVU is stated.

**NH-753B:** two no-crossing statements (deck slide 14; Main Report p. 12 table "Rail Crossings along ROW | Nil"), so it passes. A synthetic PDF tests a crossing with and without a TVU.

## D8: physical features on the Plan & Profile

There are four new drawing items, and a label or a legend entry counts:
- `pp_trees`;
- `pp_buildings` ("ADMIN BUILDING" in a toll plaza layout is a proposed building and is excluded);
- `pp_utilities` (electric/telephone poles or lines, transformers);
- `pp_underground` (OFC, cables, pipelines, mains, sewers).

**Rule DRAW-FEATURES** (`required_item`, orange): cites TOR 4.11.2.2 (vi).

**NH-753B:** the legend lists electric poles and transformers. No trees, buildings or OFC/pipelines appear in the text of 83 sheets, which gives 3 orange findings. The Main Report itself lists "LT/HT and EHT Lines and OFC" among the utilities in the proposed ROW.

Burial grounds, places of worship and water bodies are not checked: a road may genuinely have none, and their absence is not a finding.

## Not done (honest limits)

- **E14:** skipped at the user's request (IRC:SP:84 widths are not in `references/`).
- **J8 (one drainage sheet per 5 km):** the TOR clause is confirmed (4.12.7 (3)). NH-753B has no drainage drawings, so a sheet counter could not be tested on the real sample, and DRAW-SET already reports the missing drainage layouts.
- **J9 (drain lengths):** waits for Codex batch 5.
- **A18 (notations as per IRC:71):** IRC:71 is not in `references/`. Comparing symbols across drawings needs vision.
- **G21 by drawing:** whether the shoulder hatch matches the carriageway is a vision task. The AI check reads only what the reports say.
- **Cache:** CACHE_VERSION is now "35" (new parsers, new report items).
