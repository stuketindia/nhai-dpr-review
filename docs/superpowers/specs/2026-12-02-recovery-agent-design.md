# Recovery agent: when a DPR names things differently, the AI suggests where to look; code still reads

**Date:** 2 Dec 2026. **Asked by the user:** "what if that name or heading is with some another name in diff dpr? … set an agent which, if the check fails, checks why it failed and helps the code receive the correct files."

## The one rule

The agent only ever answers **"in this DPR, the thing you look for is called X"**, and X must be copied exactly from a list of labels code took from the document. It never supplies a value. Code re-runs its own parser with X added as an alternative name, and every value is verified at its page, cell or slide as always. If nothing new verifies, the suggestion is thrown away.

## Scope of this first version

These parsers use fixed names today and are not being changed by Codex's batch 3:

| Vocabulary key | Used by | Fixed today as |
|---|---|---|
| `sheet.curve_h` | `excel_curves.parse_curve_report` | sheet "HCR Data" |
| `sheet.curve_v` | same | sheet "VCR DATA" |
| `sheet.widening` | `excel_curves.parse_widening_ref` | sheet "Widening" |
| `sheet.tcs_schedule` | `excel_cost` TCS schedule | sheet "TCS Schedule" |
| `table.clearance_header` | `project_facts.parse_clearances` | a first-row cell matching "clearance" |
| `table.clearance_answer` | same | a column matching "required" |
| `table.feature_header` | `summary.parse_feature_counts` | a cell matching "features" |
| `table.cost_amount_header` | `summary.parse_cost_lines` | a cell matching "amount" |

Document classification is left until batch 3 is merged, because batch 3 rewrites `inventory.py`.

## How it works

1. **Vocabulary** (`src/dpr_ingest/vocab_names.yaml` plus `names.py`). Each key has a description for the agent ("the sheet that lists horizontal curves: one row per curve with its radius and chainage"), the built-in regexes or names, and examples. Parsers ask `names.match(key, text)` / `names.find_sheet(key, wb)` instead of holding a literal. With no aliases, the behaviour is identical to today, which the existing tests prove.
2. **Expectation table** (`recovery.EXPECTED`): doc type → (record type, vocab key, re-run function). For example, `curve_report` → `h_curve` via `sheet.curve_h`; `presentation` → `clearance` via `table.clearance_header`.
3. **Detection:** after the file's parsers run, if a document of that type produced **no** record of an expected type, a recovery ticket is opened. Partial misses (one odd row) are out of scope for v1.
4. **Candidates (code):**
   - all sheet names, each with its first non-empty row, for workbooks;
   - the first row of every table, for PDF and PPTX tables;
   - each candidate numbered and capped (at most 60 candidates and 6,000 characters).
5. **Question (AI):** "The tool looks for: <description>. It normally appears as: <examples>. Which ONE of these labels from this document plays that role? Reply {"candidate": <number> | null, "reason": "…"}." Untrusted-text precautions as in `ai_review.py`: a random block marker, and an instruction to ignore instructions inside the document.
6. **Validation (code):**
   - the number must be one of the listed candidates;
   - the alias becomes an escaped literal, either an exact sheet name, or a `\b…\b` phrase for a header;
   - only that file's parser is re-run, with the alias;
   - the new facts go through `verify_all`;
   - if zero verified facts result, the alias is rejected (`alias_rejected`).
7. **Marking:** facts found through an alias get `reason = "via_alias:<key>=<label>"` and `verification = needs_check`. So every finding built on them is orange: "read through a name the AI suggested: 'Clearance Needed?'; confirm". They are never green until an officer approves the name.
8. **Records:** a table `alias_suggestions` in the package DB with key, label, file, doc_type, facts_found, status (suggested / rejected) and the AI's reason. The dashboard's Project page lists them. Approving one (with a reason, kept in the settings history) writes it to `approved_names.yaml` in the project's folder (`out/` for the command-line build), which the vocabulary loads, so the next build reads it as a normal name (green). This needs the officer's name and a reason, like other settings.
9. **No key:** no recovery runs. The checks stay red "nothing of this kind read", as today, and the coverage report lists the expected-but-missing record types so the officer knows where to look.

## Testing without a second DPR

**Variant copies of NH-753B, made in a temp folder by the tests:**
- the curve report workbook with its sheets renamed ("HCR Data" → "Horizontal Alignment Report");
- the PATSC deck with "Clearance Required" → "Whether Needed (Y/N)" and "Features" → "Salient Items";
- the cost workbook with "TCS Schedule" → "Cross Section Chainages".

**For each variant:**
- (a) today's parser finds nothing (red);
- (b) with a fake model that picks the right candidate, the records come back and verify, marked `via_alias`;
- (c) a fake model that answers a label not in the list, or a wrong candidate, gets rejected with no facts kept;
- (d) an approved alias read on the next build is green.

## Not in v1

- Partial misses.
- PDF heading synonyms for running text (land, length and toll statements).
- Document classification (after batch 3).
- Learning across projects beyond the approved-names file.
