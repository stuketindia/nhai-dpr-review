# Junctions: Schedule B vs Main Report

**Date:** 1 Dec 2026. **Asked by the user:** "Yes, continue" (next red group after pavement layers).

## Found in NH-753B

- **Schedule B §3.1:**
  - 3.1.1 major junctions (3) and 3.1.2 minor intersections (26);
  - 3.2 at-grade intersections below grade separators;
  - columns: design chainage, junction type (X / T / Y), leads to, median opening, category, crossroad width and length.
- **Main Report §6.7:** the same three lists (6.7.1, 6.7.2, 6.7.3 / Table 6-16).
  - Its minor list numbers to 25, against Schedule B's 26.
  - The summary table (p. 57) says "Major Junctions (Nos.) 05 03" and "Minor Junctions (Nos.) 45 49" (existing vs proposed).
- **Plan & Profile:** only a legend entry "ROAD INTERSECTION" per sheet, with no chainage. Junction presence on the drawings is therefore not checkable from text.

## Records

| Record | Fields | Source |
|---|---|---|
| `junction` | ch_km (design, from the header), jtype (X / T / Y, from the first letter, or "Cross"), leads_to, category (major / minor / grade_separated, from the heading above the table, carried over to continuation pages with the same header) | Schedule B and Main Report |
| `junction_count` | category, stated (the proposed count in the summary table), listed (the number of `junction` rows of that category in the same document), diff | Main Report |

`junction` rows link across documents by chainage within 50 m and the same type (link type `junction`).

## Rules

| Rule | Check | Severity |
|---|---|---|
| STR-JUNCTIONS (was manual) | every Schedule B junction is in the Main Report lists | Major |
| MR-JUNCTIONS-SCHB (new) | every Main Report junction is in Schedule B | Major |
| MR-JUNCTION-COUNT (new) | the Main Report summary count equals the number of junctions its own tables list | Minor |

## Generality

- Junction tables are found by their header words ("junction type" / "type", "leads to", "design chainage").
- The summary rows are found by "Major/Minor Junctions (Nos.)". If they aren't found, MR-JUNCTION-COUNT is red with the reason.
