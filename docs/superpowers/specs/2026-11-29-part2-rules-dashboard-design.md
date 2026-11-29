# Part 2: Editable Rule Engine + Officer Dashboard

**Project:** NHAI Hackathon 8.0 entry (AI-assisted DPR review)
**Deadline:** 7 Dec 2026, 11:00 IST
**Builds on:** Part 1 (`src/dpr_ingest`, merged to `main`): facts, sources, rule-ready flat tables, links, chunks, click-to-source viewer, test-set scorer, exception agent.
**Status:** Draft for approval

---

## 1. Why

NHAI wants every item in a DPR checked and every finding explained, instead of officers sampling by hand. They also say the codes and circulars keep changing. Part 2 turns part 1's verified facts into **findings**. Each finding carries a severity, the evidence on every side (clickable, highlighted), the clause it relies on and a suggested fix, and is marked *machine finding, for officer review*. Officers can **change the rules themselves** and **review findings in one dashboard**, then export an observation letter.

This is also the hackathon deliverable officers and judges actually see: a complete dashboard, not a script.

## 2. Goals, non-goals, anti-goals

**Goals**
- A rule engine where every rule is **data** (limits, conditions, severity, clause, fix text, on/off). Officers can edit rules and add new ones in the dashboard without code, as long as the rule fits one of the check types in §5.
- Every rule edit is versioned with who, when and why. Every finding records the rule version that produced it.
- A "preview impact" button: before saving a rule change, show how many findings it adds or removes.
- An officer dashboard (layout A, chosen by the user): an **Overview** landing page, a **Findings** inbox with side-by-side evidence and Accept / Edit / Reject, **Rules**, **Documents & data** (part 1's tables and click-to-source), **Search**, **Export**, and **Project** (upload a DPR package and run it).
- A starter catalogue of about 25 rules taken from IRC:SP:84-2019 and IRC:SP:23 (official texts read on 29 Nov from law.resource.org), plus cross-document, completeness and BOQ-arithmetic rules.
- Export an observation letter (.docx) and a findings register (.xlsx) containing only officer-accepted or officer-edited findings.
- Review decisions survive a re-run: the same finding on unchanged evidence keeps its decision.

**Non-goals (for the 7 days)**
- Real login or roles. Officers type their name once, it is stored in a cookie, and it is recorded on edits and decisions. Rule changes take effect immediately, with no approval workflow (see §12).
- A free-text rule language (approach C was rejected).
- Chat / question answering (part 3). The Search screen uses the existing keyword search.
- Several projects at once in the UI. The data model is per-project, but the demo runs one project at a time.
- A React or other single-page frontend.

**Anti-goals**
- A rule change that quietly removes findings with no trace. Every change needs a reason, is logged, and shows its impact first.
- A finding without clickable evidence, or with evidence that isn't the stored, verified fact.
- AI deciding pass or fail. Rules are code plus data. No model is involved in part 2's decisions.
- Findings about our own reading errors presented as DPR errors. `needs_check` facts produce *data quality* notes, never compliance findings, unless the rule is specifically about invalid values (e.g. `#REF!`).

## 3. What the data shows (recon, 29 Nov)

These come from running probes on `out/nh753b.db` against the official limits.

| Check | Result on NH-753B |
|---|---|
| Radius < 250 m (SP:84 Table 2.6 absolute minimum) | **4 curves at 230 m** (curve report HC#78/84/86/104; drawings HIP 138+724.65, 139+865.11, 140+112.32, 143+839.92). The DPR's curve report cites the SP:73 (2-lane) table. |
| Radius 250 to 400 m (allowed only in sections listed in Schedule B) | 47 curves |
| Design speed 80 km/h (minimum; must be listed as a deviation in Schedule D, SP:84 2.2.2) | 59 curves (curve report), 55 HIP labels |
| Gradient > 3.3% limiting / 2.5–3.3% (SP:84 Table 2.8) | 18 / 42 grade values |
| Crest/sag K vs SP:23 (SSD 180 m @100, 130 m @80) | all pass; 80 km/h sag curves sit at K = 27.9 against 27.93 (rounding) |
| Superelevation (SP:84 2.9.3) | all pass |
| VUP/LVUP clearances (SP:84 2.10.2) | pass; **PUPs at 3.0 m** (2019 has only SVUP at 4 m) |
| Existing pipe culverts < 0.9 m (SP:84 7.7 says replace) | Schedule A has 0.6 m pipes |
| BOQ | **89 `#REF!` cells**; 4 lines where quantity × rate ≠ amount |
| Drawings vs curve report (97 linked curves) | all agree on radius and design speed |
| Plan & Profile structure labels | **257 labels** (`TYPE: MNB · CHAINAGE: 117+585 · SPAN: 4X8m`), not yet extracted |

## 4. Approaches considered

**Editability** (user chose **B**)

| | How | Trade-off |
|---|---|---|
| A | Limits in a YAML file | Simple, but officers won't edit files |
| **B** | Rules are data in the DB, edited on a Rules screen, built from a fixed set of check types; versioned with reasons; impact preview | About a day more than A. New *kinds* of logic still need code, which is rare because most IRC rules are thresholds or comparisons. |
| C | A small rule language users type | Most flexible, but easy to write rules that check nothing or everything; hard to make safe in 7 days |

**Dashboard layout** (user chose **A**): an overview landing page, with the findings inbox (layout B's two-pane review) as the Findings screen.

**Front-end technology** (author's call): server-rendered pages (FastAPI + Jinja2) with **htmx** for in-place updates, plus hand-written CSS and server-drawn SVG charts. This extends part 1's viewer, keeps everything in Python, and needs no build step and no CDN (works offline on a government network). A React SPA would look slicker, but costs 2–3 days we don't have and splits the codebase.

## 5. Rule model

### 5.1 Check types (the only code the officer can't change)

| Type | Officer sets | Produces a finding when |
|---|---|---|
| `threshold` | table, field, operator (≥ ≤ > < = ≠), limit **or** a limit-by lookup (e.g. limit depends on `design_speed_kmph`), optional conditions (`type = VUP`, `doc_type = schedule_b`, `radius_m < 400`…), tolerance, display scale/unit | a row's value breaks the limit |
| `match` | link type (structure / tcs / curve), two doc types, field(s) to compare, tolerance | two linked mentions disagree |
| `presence` | source table + filter, target doc type, link type | an item in A has no link to any item in B |
| `formula` | one of the fixed formulas: `row_product` (a × b = c), `group_sum` (Σ children = total), with tolerance | the arithmetic doesn't hold |
| `within_range` | source table + filter, a **range table** (sections listed in another document, e.g. Schedule D Annexure II deviation sections, Schedule B sharp-curve stretches) + optional matching field (e.g. speed), tolerance | the item's chainage is not inside any listed range (with a matching field value) |
| `invalid_value` | doc type(s), patterns (`#REF!`, `#DIV/0!`, `#VALUE!`…) and/or "facts flagged unparseable" | a matching value exists |
| `required_document` | doc type | the document is missing from the package |

Conditions are a list of `{field, op, value}` ANDed together. They are not a language. Fields come from a dropdown of the chosen table's columns.

### 5.2 Rule record

```
rules(rule_id, version, enabled, check_type, title, category, severity, params_json,
      clause, clause_source, clause_page, suggested_fix, message_template,
      author, reason, created_at, is_current)
```
- `message_template` uses placeholders, e.g. `"Radius {radius_m} m is below the absolute minimum {limit} m"`.
- An edit inserts a new version (`is_current` moves to it). Old versions are never changed.
- `clause_source` is a link to the code text (law.resource.org URL) and `clause_page` is its page. A short paraphrase of the clause is stored, not the full copyrighted text.
- The seed catalogue lives in `rules/catalogue.yaml` and is loaded into the DB on first run. It can be **exported back to YAML** (for backup and review in git) and **imported** (versioned like any edit).

### 5.3 Project settings (used by conditions)

`project_settings`: terrain (`plain_rolling` default for NH-753B, per Schedule D / TCS sheet "Plain"), ruling and minimum design speed, project limits (116.670–172.900). These are editable on the Project screen and versioned like rules. Rules refer to them as `{setting.terrain}`, etc.

## 6. Starter catalogue (seeded, editable)

Limits are from **IRC:SP:84-2019** (official text) unless marked. *SP:23* formulas: crest K = SSD²/440 (eye 1.2 m, object 0.15 m), sag K = SSD²/(150 + 3.5·SSD); SSD from SP:84 Table 2.7 (100→180 m, 80→130 m).

| ID | Type | Rule | Limit | Severity | Clause |
|---|---|---|---|---|---|
| GEO-R-ABS | threshold | Radius ≥ absolute minimum (plain/rolling) | 250 m | Critical | SP:84 Table 2.6 |
| GEO-SPEED-DEV | within_range | Every curve designed below ruling speed (80 km/h) lies inside an 80 km/h section listed in Schedule D Annexure II | speed match, ±0 m | Major | SP:84 2.2.2 |
| GEO-R-DES | within_range | Radius < 400 m lies inside a section listed in Schedule D (deviation) or Schedule B (sharp-curve stretches) | 400 m | Minor (*interpretation to confirm*: SP:84 says "Sections as indicated in Schedule B") | SP:84 2.9.4 |
| GEO-E-MAX | threshold | Superelevation ≤ 7% | 7 % | Major | SP:84 2.9.3 |
| GEO-E-5 | threshold | Superelevation ≤ 5% where radius ≥ desirable minimum | 5 % if R ≥ 400 | Minor | SP:84 2.9.3 |
| GEO-GRADE-LIM | threshold | Gradient ≤ limiting | 3.3 % | Major | SP:84 Table 2.8 |
| GEO-GRADE-RUL | threshold | Gradient ≤ ruling (exceed only for short lengths) | 2.5 % | Advisory | SP:84 Table 2.8 |
| GEO-K-CREST | threshold (limit-by speed) | Crest K ≥ SSD²/440 | 100→73.6, 80→38.4 | Major | SP:23 + SP:84 T2.7 |
| GEO-K-SAG | threshold (limit-by speed) | Sag K ≥ SSD²/(150+3.5 SSD) | 100→41.5, 80→27.9 (tol 0.05) | Major | SP:23 + SP:84 T2.7 |
| GEO-VC-MINLEN | threshold | Minimum vertical curve length | *to confirm* | Minor | SP:23 (scanned table) — **seeded disabled** |
| STR-VUP-VC / -HC | threshold | VUP clearance vertical / horizontal | 5.5 m / 20 m | Critical / Major | SP:84 2.10.2 |
| STR-LVUP-VC / -HC | threshold | LVUP vertical / horizontal | 4 m / 12 m | Critical / Major | SP:84 2.10.2 |
| STR-SVUP-VC / -HC | threshold | SVUP vertical / horizontal | 4 m / 7 m | Major | SP:84 2.10.2 |
| STR-PUP-VC | threshold | PUP vertical clearance (2019 has no PUP class; SVUP used) | 4 m | Advisory | SP:84 2.10.2 |
| STR-PIPE-NEW | threshold | New pipe culvert diameter (Schedule B, status new) | ≥ 1.2 m | Major | SP:84 7.7(ii) |
| STR-PIPE-OLD | threshold | Existing pipes < 0.9 m must be replaced (Schedule A) | ≥ 0.9 m | Advisory | SP:84 7.7(iii) |
| XD-SCHB-DRAW | presence | Every Schedule B structure appears on the Plan & Profile | link ±50 m, same type | Major | cross-document |
| XD-SPAN | match | Schedule B vs drawing span agree | total span ±0.1 m | Major | cross-document |
| XD-CURVE | match | Drawing vs curve report: radius, design speed agree | ±0.01 m, exact | Major | cross-document |
| XD-TCS | presence + match | TCS schedule segments covered by the cost-estimate TCS sheet with the same TCS code | overlap ≥ 50% | Major | cross-document |
| BOQ-ARITH | formula row_product | qty × rate = amount | ± ₹1 | Major | arithmetic |
| BOQ-INVALID | invalid_value | Error values (`#REF!` etc.) in the cost estimate | — | Critical | arithmetic |
| BOQ-RECAP | formula group_sum | Sub-estimates add up to "Total Civil Cost" | ± ₹1 | Major | arithmetic |
| COMP-DOCS | required_document | Required documents present (part 1 `expected_docs.yaml`) | — | Critical | MoRTH/NHAI DPR deliverables |
| DQ-UNREAD | invalid_value (facts `needs_check`) | Values we could not read reliably (data quality, not a DPR error) | — | Advisory | tool note |

## 7. Findings

```
findings(id, run_id, rule_id, rule_version, severity, category, title, message,
         record_keys_json, fact_ids_json, values_json, limit_json,
         clause, suggested_fix, fingerprint, evidence_hash, created_at)
reviews(fingerprint, status [open|accepted|rejected|edited], officer, note,
        edited_title, edited_message, edited_severity, decided_at, evidence_hash)
runs(run_id, started_at, finished_at, rules_snapshot_json, triggered_by, counts_json)
```
- **fingerprint** = hash(rule_id + sorted record keys + compared fields). It is stable across re-runs.
- **evidence_hash** = hash of the evidence values. If a re-run produces the same fingerprint with the same evidence_hash, the earlier review decision applies automatically. If the evidence changed, the finding reopens with a note "evidence changed since review".
- Every finding links its fact ids → sources → highlighted page or cell (part 1 viewer).
- Each finding is labelled "Machine-generated finding — for officer review" until reviewed.
- Rules run in about 5 seconds on the NH-753B DB. A run happens after ingestion, after any rule save, and on demand.

## 8. Dashboard screens

1. **Overview** (landing): project header (name, chainage range); severity tiles (open / accepted counts); findings by document and by category; package completeness (documents found, values read, % verified, picture pages unread); a **chainage strip** (SVG) plotting findings along the road, where clicking a mark filters the Findings screen; last run and rule changes since.
2. **Findings** (inbox): filters (severity, category, rule, document, status, chainage range); a list on the left and, on the right, the selected finding with **evidence side by side** (rendered page crops or Excel windows with highlights), values vs limit, clause with source link, suggested fix, and **Accept / Edit / Reject** with a note. Keyboard: J/K to move, A/R to decide.
3. **Rules**: the table of rules (filter, on/off toggle), an edit form per check type (dropdowns for table and field), a required reason, **Preview impact** (+n / −n findings, with examples), **Save & re-run**, history per rule, **New rule** wizard (check type → table → field → limit → severity/clause/fix), and YAML export/import.
4. **Documents & data**: part 1's flat tables, fact pages, re-read tickets, coverage report.
5. **Search**: part 1's keyword search across all pages (part 3 will add questions and answers).
6. **Export**: the observation letter (.docx: grouped by severity, numbered observations with document/page/cell references, clause, fix, officer name and date, a "machine-assisted review" note) and the findings register (.xlsx, all findings with status).
7. **Project**: upload a package (zip or multiple files) → runs part 1 ingestion + rules in the background with a progress bar; project settings (terrain, speeds, limits); run history.

## 9. Part 1 additions needed

- **Plan & Profile structure labels** → `structure` facts for `plan_profile` (TYPE / CHAINAGE / SPAN label groups, ~257 labels), with labels repeated on overlapping sheets kept once. This is needed for XD-SCHB-DRAW and XD-SPAN. Type words mapped via vocab (HPC → PIPE_CULVERT, FOB → new type FOB).
- `v_curves` flat table: add `grade_in`, `grade_out` columns (additive), and fix the missed "Minimum K for Stopping" column.
- Ingestion callable from the dashboard (background task) with progress events.

- **Range tables** → new record type `listed_section` (from_km, to_km, speed_kmph / description, doc_type): Schedule D Annexure II "Deviation in Design Speed" table and Schedule B's deficiency/sharp-curve table, both via the existing header-mapped PDF table parser.

## 10. Testing & accuracy

- Each check type: unit tests on a synthetic store (pass, fail, tolerance edge, missing value, condition filtering).
- Real-data tests: the 4 × 230 m radius findings; `#REF!` findings; XD-CURVE produces 0 findings; K-sag tolerance keeps the 27.9 curves passing at tol 0.05 and failing at tol 0.
- Rule editing: a new version is created, the old one is unchanged, a reason is required, the impact preview matches the post-save run.
- Review carry-over: same evidence → decision kept; changed evidence → reopened.
- Exports: the .docx and .xlsx open, and contain only accepted or edited findings, with references.
- Dashboard: page-level tests with the FastAPI TestClient, plus a manual click-through in the browser.

## 11. Build order (7 days to the 7 Dec deadline, shared with docs and video)

1. Day 1: rule model, catalogue seed, the 7 check types, findings and runs, CLI `rules run`.
2. Day 2: P&P structure labels, v_curves columns, cross-document rules; real-data findings verified.
3. Day 3: dashboard shell (layout, Overview, Findings inbox with review actions).
4. Day 4: Rules screen (edit, versions, preview impact, new-rule wizard, YAML export/import), Project upload/run.
5. Day 5: Export (.docx/.xlsx), polish, Search, end-to-end demo run.
6. Days 6–7: part 3 (if any), concept note, technical documentation, accuracy table, demo video, buffer.

## 12. Decisions taken by the author (please check)

- Front end: FastAPI + Jinja2 + htmx, no SPA, no CDN.
- No login: officer name stored in a cookie; no permissions; rule edits take effect immediately (with reason, history and impact preview). An approval workflow is listed as a future extension in the concept note.
- PUP is checked against SVUP limits as **Advisory**, because SP:84-2019 dropped the PUP class.
- The SP:23 minimum vertical-curve-length rule ships **disabled** until someone confirms the table.
- Data-quality notes (our `needs_check` values) are shown separately from DPR findings.
- The observation letter includes only officer-accepted or officer-edited findings.

## 12a. Calls made after builder review (author's calls, please check)

1. **Where things live.** Two databases. The **package DB** (one per uploaded package, part 1 as is) holds facts, sources, links, chunks and flat tables, and can be rebuilt any time. The **app DB** (`out/app.db`) holds `projects`, `rules` (all versions), `project_settings`, `runs`, `findings` and `reviews`. Rule edits and officer decisions therefore survive re-ingestion and new uploads. Uploading creates a **new project** (its own package DB). The dashboard has a project switcher, and one project is "current".
2. **One finding per object, not per mention.** Rule hits on mentions linked to each other (same curve in drawing and curve report, same structure in Schedule B and drawings) are **merged into one finding citing every source**. The fingerprint uses the sorted keys of the merged group. So NH-753B gives **4** radius findings (each showing the curve report cell and the drawing label), not 8. Rules may also be scoped to doc types by a condition.
3. **"Listed" means inside a listed range.** `listed_in` is replaced by `within_range`, which checks against range tables parsed from Schedule D Annexure II (80 km/h deviation sections) and Schedule B (sharp-curve stretches). Acceptance test: every NH-753B 80 km/h curve is checked against the Annexure II ranges. The count of curves outside them is whatever the data says, and the test pins it after a manual spot-check of 5 cases.
4. **Scope of codes.** Target is NH-753B: 4-lane, plain/rolling, **IRC:SP:84-2019** (Schedule D refers to "the Manual"). Terrain is a project setting used by rule conditions. A second limit set (e.g. SP:73 for 2-lane) can be added later as rules with a `lane_config` condition. Not built now. Radius findings stay **Critical**, because SP:84 is the applicable manual. The finding text notes that the DPR's curve report cites the SP:73 table, so the officer sees both.
5. **Deployment.** Single laptop / single server for the demo. SQLite in WAL mode. Rule runs and ingestion take a simple process-wide lock. Concurrent officer edits: the last decision wins and both are kept in review history. No real multi-user handling.

## 13. Left to the builder

- Exact CSS and visual polish, icon choice, chart styling.
- htmx swap targets and partial templates.
- Message template wording per rule.
- Background task mechanism for ingestion (thread or process) and how progress is reported.
