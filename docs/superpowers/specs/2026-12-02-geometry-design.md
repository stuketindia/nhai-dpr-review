# Batch 7: Deviations listed in Schedule D, project length

**Date:** 2 Dec 2026. **Checklist items:** E17, U5, B5, all partly. Not done: E10, E13, E14, D13 (see the last section). Built by Claude (Codex keeps batch 5 only).

## Deviations (E17, U5)

The engine already lowers a rule's findings to Advisory, with the Schedule D row cited, when a Schedule D deviation row mentions one of the rule's `deviation_keywords`. This was wired for radius (GEO-R-ABS, GEO-R-DES), gradient (GEO-GRADE-RUL) and paved shoulder (TCS-PS). Added:

- **Underpass clearances** (STR-VUP/LVUP/SVUP-VC/HC, STR-PUP-VC): keywords "clearance at underpasses". NH-753B Schedule D Sr 10, "Vertical & Horizontal Clearance at Underpasses … shall be as given in Schedule B", covers the 12 PUP clearance findings (3 m vs the 4 m minimum). They stay as findings, Advisory, with "the officer should confirm the deviation is justified".
- **Sight distance** (GEO-K-CREST, GEO-K-SAG): keyword "sight distance". Sr 7 says the "Vertical Profile design shall be done using Intermediate Sight Distance". The K checks have no findings on NH-753B, so nothing changes there.

A failing check that no Schedule D row covers keeps its full severity. That is U5's "every deviation is listed".

## Project length (B5)

- Each document's stated design chainage range (`project_limits`) now also gives a `project_length` record (end − start, derived), which links with the stated lengths.
- The TCS schedule's segment lengths, summed, give the length it covers.
- **New rules:** LEN-RANGE (Main Report stated length vs Schedule A's range, ±0.006 km) and LEN-TCS (Main Report vs TCS schedule, ±0.006 km).
- **On NH-753B:** all 56.23 km, so green. The cost workbook's TCS sheet covers only 34.72 km (136.1–170.823); XD-TCS-COVER already reports that.

## Not done (honest limits)

- **E10 (vertical curve minimum length):** GEO-VC-MINLEN stays switched off. IRC:SP:23's table is not in `references/`.
- **E14 (median, earthen shoulder, ROW, service road, footpath widths vs SP:84):** IRC:SP:84-2019 is not in `references/`, and no limit can be quoted. Schedule D Sr 3, 5 and 6 also declare these widths "as per Schedule B / TCS".
- **E13 (Main Report widths vs TCS):** the Main Report states widths only in TCS figure titles (e.g. "5.50 m Service Roads"), and the TCS sections do not parse service-road widths. Nothing comparable.
- **D13 (KMZ vs P&P):** the KMZ is an AutoCAD export (569 placemarks, 9,080 unnamed line pieces) with no labelled centreline. Identifying one heuristically and comparing lengths was judged not reliable enough for this batch. Later done with the KMZ's named chainage markers instead: see `2026-12-02-remaining-items-design.md`.
