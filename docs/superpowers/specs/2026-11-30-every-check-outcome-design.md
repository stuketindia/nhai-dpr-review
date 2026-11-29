# Every check gets a result, on any DPR

**Date:** 30 Nov 2026. **Asked by the user:** "we have to make it work on every dpr … not leaving any check or advisory"; "i just want every check and advisory done successfully, either it's in green, orange or red confidence".

## The problem today

A rule that finds no input data produces no findings. On the officer's screen, that looks the same as "checked, all fine". On a DPR whose layout we don't recognise, many rules would silently "pass". Two check types go further: if the target document or the listed sections read as empty, `presence` and `within_range` flag *every* item, which is a storm of false findings.

## What changes

1. **Every enabled rule records an outcome on every run** (new table `rule_outcomes` in the app DB):
   - `status` is one of:
     - `passed`: checked, no issue;
     - `issues`: checked, findings raised;
     - `not_checked`: no data to check.
   - `confidence`:
     - **green**: every item the rule applies to was checked;
     - **orange**: checked partly; some items had no readable value or couldn't be classified. The reason gives the counts;
     - **red**: not checked. The reason says which document the data comes from, and whether it is **not in the package** or **present but nothing was read from it (layout not recognised)**. The officer must check it by hand.
   - `checked`, `skipped` (counts), `reason`.
2. **No false-finding storms.** `presence` returns nothing when the target document has no items of that kind. `within_range` returns nothing when no listed sections of the required kind exist. The outcome is red "not checked" instead.
3. **New check type `manual`** for checks we haven't automated yet: params `what` (what the officer checks) and `docs` (where). It never produces findings. Its outcome is always red: "Not automated yet: officer to check <what> in <document> (present / not in package)". The checks list is therefore complete from day one; automating a check later changes its type, not the list.
4. **Catalogue additions (manual checks):**
   - the Schedule C facility checks not yet parsed;
   - pavement design (IRC:37);
   - traffic and capacity (IRC:64);
   - road furniture (SP:84 §9, IRC:67, IRC:35);
   - Main Report design standards against SP:84.

   Clause numbers are stated only where they have been read. Otherwise the clause says "clause to be confirmed".
5. **Dashboard and export:**
   - Overview shows a "Checks" panel: N checks; passed / issues / not checked; green / orange / red.
   - The Rules list shows each rule's last outcome.
   - A new **Checks** screen lists every check with its outcome and reason.
   - The export adds a "Checks performed" table, so the observation letter says what was and wasn't checked.

## Rules for the outcome (per check type)

| Check type | Items checked | Skipped (orange) | Red when |
|---|---|---|---|
| threshold | rows passing the conditions with a numeric field | rows with a missing value for a condition field, rows with no numeric value, `limit_by` key with no limit | no rows pass the conditions |
| presence | source rows passing the conditions | — | no source rows, or the target document has no items of that kind |
| within_range | rows with a chainage | rows without a chainage | no rows, or no listed sections of the kinds required |
| match | links between doc_a and doc_b items | links where a compared field is missing on one side | no such links |
| formula (row_product) | rows with all three values | rows missing one of them | no rows |
| formula (group_sum) | total rows with members | totals with no members | no total row |
| invalid_value | facts scanned in the doc types | — | no facts from those documents |
| required_document | the documents listed (package inventory) | — | never |
| manual | — | — | always (not automated) |

## Not in scope here

Building the parsers that turn the manual checks into automated ones; that comes next, one area at a time (Schedule C is already started).

## Calls made while building (author's calls, please check)

- **A fourth status, `nothing_to_check`.** A rule can legitimately find no item of its kind, for example no SVUP in the project. That is orange, "confirm there really are none", not red. If a project setting excludes the rule (for example a terrain the project doesn't have), it is green, "does not apply".
- **Copies of one object count once.** The same curve in the curve report and on the drawing, joined by a part 1 link, is checked if either copy was checked. Without this, drawing copies (which print no superelevation or clearance) showed as "not checked".
- **Rule switches:**
  - `flag_without_ranges` keeps the GEO-EXTRA-WIDTH behaviour: absence of widening sections *is* the finding.
  - `missing_ok` marks rules where a missing value means "does not apply": the last land-use stretch has no next stretch, and radius bands above 300 m need no widening.
- **Switched-off rules are listed as red** ("Switched off, so not checked"), so turning a rule off never hides a check.
- **Red reasons tell three cases apart:**
  - the document is not in the package;
  - the document was read but has none of the kind;
  - the document is present but nothing was read from it (layout not recognised).
- **Catalogue sync.** An existing app DB gets new catalogue rules and updates to rules the system still owns. Rules an officer has edited are never changed. The dashboard re-runs the rules once at start-up after a catalogue change, or if the last run predates outcomes.
- **The manual-check list (22 entries) is my proposal**, built from the areas the DPR covers. Officers can edit it on the Rules screen like any rule. Clause numbers marked "to be confirmed" have not been read yet.

## Schedule C (built in the same batch)

- **Facilities parser (generic).** A table qualifies if it has a `Side` column, one chainage column and no `To` column. Its kind (truck lay-bye, bus shelter, rest area) comes from the heading just above the table, and that heading is cited. A table continued on the next page under a repeated header keeps the heading's kind. The chainage system comes only from the column header, so "From" alone gives "not stated" for the bus shelters.
- **Plantation.** The existing range parser already reads it; a `Trees` / `Plantation` header now marks the kind `plantation`. FAC-PLANTATION checks length = To − From for all 69 stretches.
- **Sub-totals fixed (affects every DPR).** A "Total" row now adds up only the rows since the previous total in the same table, and Sub-total and Grand-total rows are never counted as members. Before this, the grouped road-sign tables gave false differences. Schedule C now has one real slip: trees printed 4,051, sum 4,050 (recounted independently).
- **Lay-byes on the drawings.** A "TRUCK LAY-BYE" label is placed between its two nearest plan-view chainage marks (marks on the regular 50 m spacing, not the profile's grid band). It is accepted only when it sits alongside that stretch; legend entries get no chainage. The derived chainage cites the label and both marks. FAC-TRUCK-LAYBY allows ±100 m and is capped at orange. On NH-753B both lay-byes are found: 141+800 → 141.800 and 144+900 → about 144.97.
