# Guide for implementing check batches (read fully before starting)

You are adding review checks to an NHAI DPR review tool built for NHAI Hackathon 8.0 (deadline 7 Dec 2026). An NHAI officer uses it to review a consultant's Detailed Project Report (DPR). For each check, the tool says green (checked, fine), orange (partly checked, or a person must judge) or red (could not check, with the reason), and lists findings with citations.

The owner's principle is **"being honest and high accuracy is the game."** A wrong green is the worst possible bug. A red that honestly says "not found" is fine.

## 0. The batches, and the order to do them

| Batch | File | Items | Depends on |
|---|---|---|---|
| 3 | [batch-3-completeness.md](batch-3-completeness.md) | A3 A4 A5 B1 B4 B6 B11 V2 V3 | adds the `required_item` check type that later batches reuse |
| 4 | [batch-4-traffic-pavement.md](batch-4-traffic-pavement.md) | C1 C5 C10 C13 C16 G8 G11 G14 G21 G24 | — |
| 5 | [batch-5-cost.md](batch-5-cost.md) | S4 S11 S13 S15 P2 P8 Q4 N10 F5 T3 | S4 can reuse batch 3's `required_item` |
| 6 | [batch-6-structures-facilities.md](batch-6-structures-facilities.md) | K10 M3 M4 M8 J4 J8 J9 N9 | J8 uses batch 3's drawing kinds |
| 7 | [batch-7-geometry.md](batch-7-geometry.md) | E10 E13 E14 E17 U5 B5 D13 | — |

**Do them one at a time, in this order: 3, 5, 4, 6, 7.** Start each from the latest `main`, after the previous PR is merged. Every batch edits the same shared files (`catalogue.yaml`, `outcome.py`, `store.py`, `pipeline.py` `CACHE_VERSION`, README and checklist counts), so parallel branches would conflict.

## 1. Setup

```bash
uv sync                                                        # Python 3.13 env
uv run python -m dpr_ingest run data/extracted --db out/nh753b.db   # build the sample package DB (~1–5 min)
uv run python tools/outcomes.py                                # every check's colour and reason on the sample
uv run python tools/outcomes.py RULE-ID OTHER-ID               # ... plus those rules' findings
uv run pytest -q                                               # full suite, ~17 min, must pass
uv run python -m dpr_ingest dashboard                          # officer dashboard at http://127.0.0.1:8800
```

- **The sample DPR is NH-753B** (GJ/MH Border – Sagbara – Dediapada – Netrang, design chainage 116+670 to 172+900). It lives in `data/extracted/`, which is gitignored and local only:
  - `Reports/`: Main Report, Traffic Survey Report, Pavement Design Report
  - `Technical_Schedules/`: Schedules A–D
  - `Typical_Cross_Sections/`: TCS schedule and TCS drawings
  - `Plan_Profile_Alignment/`: Plan & Profile, road furniture drawing, curve report (xlsx), alignment KMZ
  - `PATSC_Documents/`: PATSC deck (pptx) and cost estimate workbook (xlsx, 77 sheets)
- **Tests that need the sample are skipped when `data/` is missing** (see `tests/conftest.py`). A green run without `data/` proves nothing, so run on a machine that has `data/extracted/`.
- **Official sources** are in `references/`, also local only:
  - `references/nhai/tor.txt`: the DPR Terms of Reference, cited as "TOR x.y"
  - `references/nhai/appvii.txt`: RFP Appendix VII checklists, cited as "S1-…" to "S6-…"
  - `references/nhai/works_manual.txt`: NHAI Works Manual 2006, §3.10.1.2, cited as "WM (a)–(u)"
  - `references/nhai/sp19_2001.txt`: IRC:SP:19-2001
  - `references/irc/`: IRC:37-2019, IRC:64-1990, IRC:108-1996

  The full checklist with sources is `docs/dpr-review-checklist.md`. Your batch file lists the item IDs it covers (A3, C5 …).

## 2. How the code works (one pass, in order)

1. **Inventory** (`src/dpr_ingest/inventory.py`): finds files and classifies each into a `DocType` (`models.py`). Unknown files get `unknown`.
2. **Parsers** (`src/dpr_ingest/parsers/*.py`): one function per kind of record, taking a `FileInfo` and returning `list[Fact]`. `pipeline.PARSERS` maps each `DocType` to its parser calls. Parser output is cached in `out/cache/` per file and `CACHE_VERSION` (`pipeline.py`).
3. **Facts** (`models.Fact`): `record_type`, `record_key`, `field`, `value_raw` (the text as printed), `value_norm` (the parsed value), `sources` (`models.Source`), `method` and `inputs`.
   - Sources are either: a PDF page plus `bbox`; an Excel `sheet` plus `cell`; or a PPTX slide plus `table_id` "sN_tK" with `row`/`col`, or slide plus `table_id` "sN_shK" (text box K).
   - `inputs` lists the source fields of a derived value, as "record_key|field".
   - One record = all facts sharing a `record_key`.
4. **Verification** (`verify.py`, `pipeline.verify_all`): re-opens the file and checks that `value_raw` really is at the cited place. Derived facts (`Method.derived`) are checked through their inputs, in dependency order. Failed facts are rejected, so a value you cite wrongly simply disappears. Always assert in tests that your facts verify.
5. **Store** (`store.py`): facts go into SQLite. `FLAT_TABLES` turns record types into one row per record (`doc_type`, `record_key` + your fields), and rules query these tables.
6. **Links** (`link.py`, `link_all`): pairs of records that describe the same thing (the same structure in two documents, the same land figure). Match rules compare linked pairs.
7. **Rules** (`src/dpr_ingest/rules/catalogue.yaml`, check code in `rules/checks.py`, schema in `rules/model.py`). The check types are:
   - `threshold`: a field against a limit, with conditions, `limit_by`, `missing_ok`
   - `match`: a linked pair must agree within a tolerance
   - `presence`: a record must have a linked counterpart in a target document
   - `within_range`: a chainage must fall in listed sections
   - `formula`: row arithmetic
   - `invalid_value`
   - `required_document`
   - `manual`: not automated; shows as red "officer to check …"
8. **Outcome** (`rules/outcome.py`): for every rule, says green / orange / red and why. It needs to know which documents feed your flat table (`TABLE_DOCS`), a plural noun for your records (`NOUN`), and plain words for any field that can be missing (`FIELD_WORDS`). `confidence_cap: orange` plus `confidence_note` in a rule's params caps each of its findings at orange.
9. **Engine / dashboard** (`rules/engine.py`, `web/`): runs the rules, renders messages from `message_template` using the row's fields plus `a`/`b` (match) or `value`/`limit` (threshold), and stores officer reviews.

## 3. Recipe for a new check (copy commit `a9a6778`, which did exactly this)

Look at `git show a9a6778 --stat` and the files it touched. For each new kind of record:

1. **Spec:** write `docs/superpowers/specs/<date>-<topic>-design.md`. Follow the style of `2026-12-01-land-length-toll-clearance-design.md`:
   - what you found in NH-753B, with page, slide or sheet;
   - the records and fields;
   - the links;
   - a rules table (rule, check, severity, confidence);
   - honest limits;
   - generality.
2. **Failing tests** in `tests/test_<topic>.py`, against the real sample, using the `sample` fixture and `find(sample, "<glob>")`. Assert the exact NH-753B values you saw on the page, and assert the facts verify (copy the `verified()` helper from `tests/test_land_length_toll.py`). Add one synthetic test that links records and runs the check function, using `tests/rulehelp.py` (`store`, `add`, `rule`, `SETTINGS`). Run the tests and watch them fail.
3. **Parser** in `src/dpr_ingest/parsers/<module>.py`. Reuse these helpers:
   - `parsers/summary.py`: `table_rows(fi)` yields PDF and PPTX table cells with ready-made Sources; `_fact`; `_unique`.
   - `parsers/project_facts.py`: `texts(fi)` gives PDF page text and deck text boxes with a `locate(number, anchor)` that returns a Source; `_cell_with`.
   - `parsers/excel_util.py`: `get_sheet`, `grid`.
   - `verify.exact_hits(page, text)`: finds a token on a PDF page.

   Find sheets, columns and tables **by their header text, never by fixed names, positions or page numbers.**
4. **Wire it up:**
   - `pipeline.PARSERS` (and bump `CACHE_VERSION`)
   - `store.FLAT_TABLES`
   - `link.py` plus `link_all` (if it needs links)
   - `rules/checks.py` `LINK_TABLE`
   - `rules/model.py` `LINK_TYPES` and the `tname` map
   - `rules/outcome.py` `TABLE_DOCS`, `NOUN`, `FIELD_WORDS`
5. **Rules** in `catalogue.yaml`: insert them before `COST-RATES`. Each needs:
   - `title` (says what is wrong)
   - `category` (one of `model.CATEGORIES`)
   - `severity` (Critical / Major / Minor / Advisory)
   - `clause`, quoting the real source
   - `suggested_fix`
   - `message_template`: plain English for an officer, no internal codes such as `box_culvert`, so add a readable `name` field when needed

   If a rule replaces a `manual` one, either delete the manual rule or narrow its `what` text to what is still manual.
6. **Rebuild and look:** run `uv run python -m dpr_ingest run …`, then `tools/outcomes.py <your rule ids>`. **Open each finding's page, slide or cell and confirm it by eye.** If a finding is wrong, fix the parser; never tune a tolerance to hide it.
7. **Docs:**
   - Update the README rule count ("NN checks: XX automated and 13 listed as manual").
   - In `docs/dpr-review-checklist.md`, update the "Tool now" column of your items: `Auto \`RULE\`` only when fully covered, otherwise `Partly auto \`RULE\` (what is missing)`.
   - Regenerate the Count table: the counts must come from the rows, not be hand-typed. A row counts as Auto only when its "Tool now" starts with "Auto".
8. **Full suite** (`uv run pytest -q`, about 17 min): all tests must pass.
9. **One commit per batch** (or a few logical commits), on branch `codex/batch-N-<topic>` from `main`. Then open the PR (template below).

## 4. Hard rules (a PR that breaks one is sent back)

1. **No DPR-specific values in `src/`:** no NH-753B numbers, chainages, place names, sheet names, page numbers or slide numbers. Parsers find things by words a DPR uses ("Design Chainage", "Clearance Required", "Total") and by table structure. Standards' limits (IRC, TOR, Fee Rules) are fine, with their clause.
2. **No invented standards or rates.** Every limit, rate or minimum must be quoted from a source in `references/` (give clause and page) or from `docs/dpr-review-checklist.md`. If you cannot find it there, ship the rule with `enabled: false` and a `clause` saying "limits to confirm: <what is needed>". Say so in the PR.
3. **Every value cites its source and verifies.** Derived values list their inputs.
4. **Honest colours:**
   - The document is missing, or nothing of the kind was read: red, through the outcome layer (just make sure `TABLE_DOCS` is right).
   - Some items were not checkable: orange "checked N of M".
   - The rule involves judgement (a reason, a justification, "may count differently"): `confidence_cap: orange` with a `confidence_note`.
5. **Don't change** existing rule ids, existing parsers' output or existing tests' expectations, unless your batch file says to. If you must, explain why in the PR.
6. **Don't touch** `data/`, `out/` (except rebuilding `out/nh753b.db`), `references/`, `.claude/` or `.env`. Never write API keys anywhere.
7. **Messages are for an officer:** short, plain English, the two values and where they came from. Example: "Number of box culverts: the Main Report gives 92, the presentation 94."
8. **Test values come from the page.** If you couldn't confirm a value by looking at the page, don't assert it.

## 5. PR description template

```
## Batch N: <topic>
Checklist items: A3, A4, … (and which are fully vs partly covered)

### Rules added / changed
| Rule | Checks | Severity | Confidence | Replaces |

### Results on NH-753B
- RULE-ID: green/orange/red, "<reason line from tools/outcomes.py>"
  - finding: "<message>" (Main Report p. 46 / deck slide 12 / workbook 'Abs-Drain'!F12), confirmed by eye: yes

### Honest limits
- what is not checked and why; rules shipped disabled and what they need

### Tests
- new tests: tests/test_<topic>.py (N tests)
- full suite: "NNN passed in …" (paste the last line)

### Count
- README: NN checks (XX automated, 13 manual); checklist: Auto now = NN
```

## 6. What the reviewer (Claude) will check before merging

- Running the full suite on the machine with `data/` gives the same pass count as your PR.
- `grep` of `src/` for NH-753B values (753, 116.67, 172.9, Netrang, Sagbara, sheet names such as 'Abs-Drain') finds nothing new.
- Each finding in the PR, checked against the cited page.
- Each limit, checked against its quoted clause.
- Messages read well on the dashboard.
- Checklist counts recomputed from the rows.

## 7. Facts already in the DB you can reuse

These flat tables already exist (run `sqlite3 out/nh753b.db .tables`):

| Table | What it holds | Read from |
|---|---|---|
| `structures` | structure type, chainage, spans | Schedule A/B, P&P |
| `listed_sections` | land-use, built-up, curve-improvement sections | schedules, P&P |
| `facilities` | bus bays, truck lay-byes, toll plaza | Schedule C, road furniture |
| `tcs_segments` | | |
| `tcs_layers` | | |
| `tcs_sections` | | |
| `h_curves` | | |
| `v_curves` | | |
| `boq_items` | | |
| `cost_summary` | | |
| `qty_traces` | | |
| `layer_measures` | | |
| `design_params` | | Pavement Design Report and Main Report |
| `msa_params` | VDF per class in `extra_json` | |
| `msa_years` | | |
| `pcu_years` | | |
| `deviations` | | Schedule D |
| `junctions` | | |
| `junction_counts` | | |
| `feature_counts` | | Main Report and deck |
| `cost_lines` | cost abstract | Main Report and deck |
| `land_areas` | | |
| `project_lengths` | | |
| `toll_gaps` | | |
| `clearances` | | |
| `table_totals` | | |

Facts of record type `project_limits` hold each document's stated design chainage range (`project_limits.py`).
