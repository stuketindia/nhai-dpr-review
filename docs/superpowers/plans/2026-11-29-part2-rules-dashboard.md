# Part 2: Editable Rule Engine + Officer Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn part 1's verified facts into reviewed, explainable findings. Rules are officer-editable data, and everything runs from one offline web dashboard (Overview, Findings inbox, Rules, Data, Search, Export, Project).

**Architecture:** A separate app DB (`out/app.db`) holds projects, versioned rules, settings, runs, findings and reviews. Each project has its own part 1 package DB. Seven check types (Python functions) read a rule's parameters and the package's flat tables and return hits. The engine merges hits on linked mentions into one finding, fingerprints it, and carries review decisions across runs. The dashboard is FastAPI + Jinja2 server-rendered pages with a small vanilla-JS helper, and reuses part 1's `/render` for highlighted evidence.

**Tech Stack:** Python 3.12+ (uv), existing `dpr_ingest` package, FastAPI, Jinja2, python-multipart (uploads), python-docx, openpyxl, PyYAML, pytest + httpx TestClient.

**Spec:** `docs/superpowers/specs/2026-11-29-part2-rules-dashboard-design.md`

## Global Constraints

- No AI in pass/fail. Rules are code + data only.
- Every finding cites stored fact ids → sources. A finding with no fact ids is a bug (except `required_document`, which cites the coverage record).
- Rule edits never change an existing row: each save inserts a new version with `author` and a non-empty `reason`. Exactly one `is_current` row per `rule_id`.
- Findings store `rule_id` + `rule_version`. Reviews are keyed by `fingerprint`. The same `evidence_hash` carries the decision forward; a changed hash reopens the finding with note `evidence changed since review`.
- Severities: `Critical`, `Major`, `Minor`, `Advisory`.
- Limits seeded from IRC:SP:84-2019 / SP:23 exactly as in spec §6 (radius abs 250 m, desirable 400 m; e ≤ 7 % / 5 % if R ≥ 400; gradient 3.3 % limiting / 2.5 % ruling; crest K 100→73.6, 80→38.4; sag K 100→41.5, 80→27.9 tol 0.05; VUP 5.5/20, LVUP 4/12, SVUP 4/7; PUP 4 Advisory; new pipe ≥ 1.2 m; existing pipe ≥ 0.9 m Advisory). `GEO-VC-MINLEN` seeded `enabled: false`.
- Every finding message starts as "Machine-generated finding — for officer review" until reviewed.
- Offline: no CDN, no external JS/CSS. The dashboard binds to 127.0.0.1. (Deviation from spec §4: instead of vendoring htmx, a ~40-line vanilla `app.js` does the same partial swaps, so there is no third-party file to download or ship.)
- SQLite WAL on the app DB. One process-wide lock around ingestion and rule runs.
- Part 1 invariants still hold (no fact without source, values never changed to agree). Bump `CACHE_VERSION` when a parser's output changes.

## Review Focus

1. **A mention on two linked documents** (the same curve in curve report + drawing) must give **one** finding citing both sources, not two. → Task 7 `test_radius_findings_merged_across_documents`.
2. **A rule edited to a looser limit** must show the drop in "preview impact" and keep the old version unchanged; findings from before keep their old `rule_version`. → Task 4 `test_save_rule_versions`, Task 7 `test_preview_matches_run`.
3. **Values that are NULL / unparseable** in a threshold field must never pass silently or crash. They are skipped by threshold rules and surfaced by `DQ-UNREAD`. → Task 5 `test_threshold_skips_null_and_dq_reports_it`.
4. **Re-running after re-ingestion** with identical evidence keeps officer decisions; changed evidence reopens. → Task 8 `test_review_carry_over_and_reopen`.
5. **Rule wizard input mistakes** (unknown field, a non-numeric limit, an empty reason) must be refused with a message, never saved. → Task 12 `test_rule_form_rejects_bad_input`.

---

## File Structure

```
src/dpr_ingest/
  parsers/pdf_drawings.py        + parse_pp_structures()            (Task 1)
  parsers/pdf_tables.py          + parse_range_tables()              (Task 2)
  parsers/excel_curves.py        fix min_k header                    (Task 2)
  store.py                       + listed_sections flat table, v_curves grade cols (Task 2)
  models.py / vocab.yaml         + StructureType.FOB, HPC→PIPE_CULVERT (Task 1)
  pipeline.py                    wire new parsers, CACHE_VERSION 3   (Tasks 1–2)
  rules/
    __init__.py
    catalogue.yaml               seed rules (spec §6)                (Task 3)
    model.py                     Rule, Condition, CheckType, Hit     (Task 3)
    appdb.py                     AppDB: projects, rules, settings, runs, findings, reviews (Task 4)
    checks.py                    7 check functions                   (Tasks 5–6)
    engine.py                    run_rules, preview_rule, merge, fingerprints (Task 7)
    review.py                    decide(), carry-over                (Task 8)
    export.py                    letter .docx, register .xlsx        (Task 9)
  web/
    app.py                       create_dashboard(app_db, out_dir)   (Task 10)
    routes_overview.py, routes_findings.py, routes_rules.py, routes_project.py, routes_export.py
    templates/*.html             base + one per screen
    static/app.css, static/app.js
tests/ test_pp_structures.py, test_range_tables.py, test_rule_model.py, test_appdb.py,
       test_checks_basic.py, test_checks_crossdoc.py, test_engine.py, test_review.py,
       test_export.py, test_dash_*.py
```

---

### Task 1: Plan & Profile structure labels (part 1 addition)

**Files:** Modify `src/dpr_ingest/parsers/pdf_drawings.py`, `src/dpr_ingest/models.py`, `src/dpr_ingest/vocab.yaml`, `src/dpr_ingest/normalize.py` (span `Ø`), `src/dpr_ingest/pipeline.py`. Test: `tests/test_pp_structures.py`

**Interfaces:**
- Produces: `parse_pp_structures(fi: FileInfo) -> list[Fact]`. record_type `structure`, key `plan_profile:<TYPE>@<raw chainage>`, fields `structure_type` (raw label text, norm enum), `ch_km` (design), `span_arrangement` + derived `span_count`, `total_span_m`; method `regex`; source bbox = that label line. Grouping: each `TYPE:` line takes the nearest `CHAINAGE:` and `SPAN:` lines within 40 pt. The first mention of a key wins (sheets overlap).
- `StructureType.FOB` added. vocab: `HPC`/`hume pipe` → PIPE_CULVERT, `FOB`/`foot over bridge` → FOB.
- `parse_spans("1X1.2Øm")` → 1 span of 1.2 (strip `Ø` and a trailing `m`).
- Pipeline: plan_profile files run both `parse_plan_profile` and `parse_pp_structures`. `CACHE_VERSION = "3"`.

- [ ] **Step 1: Failing tests:**
  - `test_mnb_117585`: key `plan_profile:MNB@117+585` has `ch_km` 117.585, `total_span_m` 32.0 (4X8m), all non-derived facts `verified` by `verify`.
  - `test_box_117960_matches_schedule_b_span`: `plan_profile:BOX_CULVERT@117+960` total_span 3.0.
  - `test_counts`: ≥ 100 distinct structure keys; no duplicate (key, field).
  - `test_spans_with_diameter_symbol` (in `test_normalize.py`): `parse_spans("1X1.2Øm")["total_span_m"] == 1.2`.
- [ ] **Step 2:** Run `uv run pytest tests/test_pp_structures.py -q` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run → PASS. Run the full pipeline; `structures` table gains `plan_profile` rows and the link count rises.
- [ ] **Step 5:** Commit `feat: plan & profile structure labels`.

### Task 2: Range tables, v_curve grades, min-K column (part 1 addition)

**Files:** Modify `parsers/pdf_tables.py`, `parsers/excel_curves.py`, `store.py`, `pipeline.py`. Test: `tests/test_range_tables.py`

**Interfaces:**
- `parse_range_tables(fi) -> list[Fact]`: record_type `listed_section`, key `<doctype>:SEC#<page>.<n>`. Fields: `from_km`, `to_km` (the first two adjacent chainage cells of a row with the same chainage system, or unknown/design), `length_m`, `speed_kmph` (parsed from a cell like `80 km/h`), `description` (the remaining text cells joined), and `kind`. `kind` is `speed_deviation` if the page text contains "Deviation in Design Speed", `deficiency` if a row cell contains "Sharp Curve", `realignment` if the section contains "Realignment", else `other`. It runs on schedule_b and schedule_d.
- `FLAT_TABLES["listed_sections"] = ("listed_section", {from_km, to_km, length_m, speed_kmph, kind, description})`.
- `FLAT_TABLES["v_curves"]` gains `grade_in`, `grade_out`, `min_k_stopping`.
- excel_curves: the VCR header match uses the prefix `Minimum K for Stopping` (strip / startswith).
- Pipeline: schedule_d → `parse_range_tables`; schedule_b → structures + ranges.

- [ ] **Step 1: Failing tests:** Schedule D gives 15 `speed_deviation` sections; the first is from 118.920 to 123.070 with speed 80. Schedule B gives ≥ 8 `deficiency` sections, the first 124.000 to 124.850. `v_curves` rows have a non-null `min_k_stopping` (73.6 for 100 km/h crest) and numeric `grade_in`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS + full suite.
- [ ] **Step 5:** Commit `feat: listed-section range tables, curve grades and min K`.

### Task 3: Rule model and seed catalogue

**Files:** Create `rules/__init__.py`, `rules/model.py`, `rules/catalogue.yaml`. Test: `tests/test_rule_model.py`

**Interfaces:**
- `CheckType` str Enum: `threshold, match, presence, formula, within_range, invalid_value, required_document`.
- `Condition(BaseModel)`: `field: str, op: Literal["=","!=","<","<=",">",">=","in","not in"], value: Any`.
- `Rule(BaseModel)`: `rule_id: str` (pattern `^[A-Z][A-Z0-9-]+$`), `version: int = 1`, `enabled: bool`, `check_type: CheckType`, `title`, `category: Literal["Geometry","Structures","Cross-document","BOQ","Completeness","Data quality"]`, `severity: Literal["Critical","Major","Minor","Advisory"]`, `params: dict`, `clause: str`, `clause_source: str = ""`, `clause_page: str = ""`, `suggested_fix: str`, `message_template: str`.
- Params schema per type (validated by `Rule.validate_params(flat_columns: dict[str, list[str]])` → list of error strings):
  - threshold: `table, field, op (>=,<=,>,<), limit (number) | limit_by {field, map{str→number}}, conditions [Condition], tolerance=0, abs=false, scale=1, unit=""`
  - match: `link_type (structure|tcs_segment|h_curve), doc_a, doc_b, fields [str], tolerance=0`
  - presence: `table, conditions, target_doc, link_type`
  - formula: `kind (row_product|group_sum), table, a, b, c` (row_product: a×b=c) or `table, total_key_suffix, member_conditions` (group_sum), `tolerance`
  - within_range: `table, conditions, chainage_field, range_kinds [str], range_docs [str], match_field (optional: source field ↔ range field), tolerance_km=0`
  - invalid_value: `doc_types [str], patterns [str], include_unparseable: bool`
  - required_document: `doc_type`
- `load_catalogue(path) -> list[Rule]`. The YAML holds every rule in spec §6 (25 rows), split where the spec has "/" (e.g. STR-VUP-VC and STR-VUP-HC).

- [ ] **Step 1: Failing tests:** the catalogue loads; 27–30 rules; ids unique; `GEO-VC-MINLEN.enabled is False`; `GEO-R-ABS` has limit 250, severity Critical, clause containing "Table 2.6". Every rule's `validate_params(<real flat columns>)` returns `[]` (columns from `store.FLAT_TABLES`). A rule with `field: "nope"` returns an error mentioning `nope`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: rule model and IRC seed catalogue`.

### Task 4: App DB: projects, versioned rules, settings, runs

**Files:** Create `rules/appdb.py`. Test: `tests/test_appdb.py`

**Interfaces:**
- `AppDB(path)`: WAL, `check_same_thread=False`, `lock: threading.Lock`. Tables per spec §7 plus `projects(project_id, name, folder, package_db, created_at, is_current)` and `settings(project_id, key, value_json, version, author, reason, created_at, is_current)`.
- `seed_rules(rules: list[Rule], author="system")`: inserts only if the rules table is empty.
- `current_rules(enabled_only=False) -> list[Rule]`, `rule(rule_id, version=None) -> Rule`, `rule_history(rule_id) -> list[dict]` (with author, reason, created_at, version).
- `save_rule(rule: Rule, author: str, reason: str) -> int`: raises `ValueError` if `reason.strip()==""` or `author` is blank. The new version = max + 1; the old row's `is_current` is set to 0; no other column changes.
- `export_yaml() -> str`, `import_yaml(text, author, reason) -> list[str]` (changed ids; unchanged rules make no new version).
- `add_project(name, folder, package_db) -> int`, `current_project() -> dict`, `set_current(project_id)`.
- `get_settings(project_id) -> dict` (defaults: terrain `plain_rolling`, ruling_speed 100, min_speed 80, limits [116.670, 172.900]), `save_setting(project_id, key, value, author, reason)`.

- [ ] **Step 1: Failing tests:** `test_seed_once`; `test_save_rule_versions` (edit GEO-R-ABS to 230 with a reason → version 2 is current, version 1 is unchanged with limit 250, history has 2 rows with authors); `test_reason_required` (empty reason → ValueError, no new row); `test_yaml_roundtrip` (export → import with no changes → `[]` changed); `test_projects_current`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: app database with versioned rules and settings`.

### Task 5: Checks I: threshold, invalid_value, required_document

**Files:** Create `rules/checks.py`. Test: `tests/test_checks_basic.py`

**Interfaces:**
- `Hit(BaseModel)`: `record_keys: list[str]`, `fact_ids: list[int]`, `values: dict`, `limit: Any`, `doc_types: list[str]`, `chainage_km: float|None`.
- `CHECKS: dict[CheckType, Callable[[Rule, Store, dict], list[Hit]]]`. Signature `check_x(rule, pkg: Store, settings: dict) -> list[Hit]`.
- threshold: query the flat table, apply conditions (a condition value `"{setting.terrain}"` is substituted from settings), skip rows where the field is NULL or non-numeric, value = `field*scale` (abs if set). The limit comes from `limit` or `limit_by.map[str(int(row[limit_by.field]))]` (no map entry → skip). Breach test with tolerance: `>=` breaches if `v < limit - tol`; `<=` breaches if `v > limit + tol`. fact_ids = the row's fact ids for that field **and** the fields used in conditions/limit_by.
- invalid_value: facts in the given doc types whose `value_raw` matches any pattern (exact, case-insensitive) or (`include_unparseable` and reason = `unparseable`). One hit per fact.
- required_document: no row in `files` with that doc_type → one hit with empty fact_ids and `values={"doc_type": …}`.

- [ ] **Step 1: Failing tests** (synthetic store via part 1 `Store` + `build_flat_tables`):
  - `test_threshold_min`: radius 230 with limit 250 → 1 hit; 250 → 0; 249.96 with tol 0.05 → 0.
  - `test_threshold_conditions_and_limit_by`: VUP clearance 5.0 → hit, LVUP 5.0 → none for the VUP rule. Sag K 27.9 at speed 80 with map 80→27.93: tol 0 → hit, tol 0.05 → none.
  - `test_threshold_skips_null_and_dq_reports_it`: ch/radius NULL → no threshold hit; `DQ-UNREAD` (include_unparseable) → 1 hit.
  - `test_invalid_value_ref`: `#REF!` fact → 1 hit with its fact id.
  - `test_required_document_missing`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: threshold, invalid-value and required-document checks`.

### Task 6: Checks II: match, presence, within_range, formula

**Files:** Modify `rules/checks.py`. Test: `tests/test_checks_crossdoc.py`

**Interfaces:**
- match: for each link of `link_type` between `doc_a`/`doc_b` rows, compare each field (numbers within tolerance, text case-insensitive after collapsing whitespace). A difference → a hit with both rows' keys and fact ids, and `values={field: {doc_a: x, doc_b: y}}`. Missing values on either side → no hit (presence covers it).
- presence: rows of `table` matching the conditions whose record_key has no link of `link_type` to any row with `doc_type == target_doc` → a hit.
- within_range: rows matching the conditions; ranges = `listed_sections` rows with `kind in range_kinds` and `doc_type in range_docs`. The row is OK if `from_km - tol ≤ chainage ≤ to_km + tol` for some range and (if `match_field`) the range field equals the row field. Otherwise → hit, values include the nearest range.
- formula row_product: `|a*b - c| > tol` on rows where all three are numeric → hit. group_sum: rows whose `record_key` ends with `total_key_suffix` are totals; members = rows in the same sheet (record_key prefix before `#`) matching `member_conditions`, excluding totals; `|Σ members.c - total.c| > tol` → hit citing the total + all members.

- [ ] **Step 1: Failing tests** (synthetic): match radius 360 vs 365 → hit, 360 vs 360.005 tol .01 → none; presence: a Schedule B VUP with no plan_profile link → hit, linked → none; within_range: an 80 km/h curve at 120.0 inside 118.92–123.07 → none, at 124.0 → hit; speed mismatch → hit; row_product 10×5≠49 → hit (tol 0.5), = 50 → none; group_sum members 3+4 vs total 8 → hit.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: cross-document, range and arithmetic checks`.

### Task 7: Engine: run, merge, fingerprint, preview, real-data acceptance

**Files:** Create `rules/engine.py`. Test: `tests/test_engine.py`

**Interfaces:**
- `run_rules(app: AppDB, project_id: int, triggered_by: str) -> int` (run_id). Under `app.lock`: open the project's package Store, run every enabled current rule, **merge** hits of the same rule whose record keys are connected through `links` (union-find over all keys in the hits + the links table), build findings, write `runs` + `findings`, apply review carry-over (Task 8 hook `review.carry_over(app, run_id)`; a no-op stub until Task 8).
- `fingerprint = sha1(rule_id + "|" + ",".join(sorted(keys)))[:16]`; `evidence_hash = sha1(json.dumps(values, sort_keys=True))[:16]`.
- Message = `"Machine-generated finding — for officer review. " + message_template.format(**values_flat, limit=…)` (a missing placeholder → the template is kept raw, never crashes).
- `preview_rule(app, project_id, rule: Rule) -> dict`: run the single rule without saving → `{"before": n_current_findings_for_rule, "after": n, "added": [titles…≤5], "removed": [...]}`.
- `findings(app, run_id=None, **filters) -> list[dict]` (latest run by default) joined with review status.

- [ ] **Step 1: Failing tests** (real data: build a package DB once per module via `pipeline.run(..., use_llm=False)`; seed rules; run):
  - `test_radius_findings_merged_across_documents`: exactly **4** GEO-R-ABS findings; each has ≥ 2 fact ids from both `curve_report` and `plan_profile`.
  - `test_curves_agree_no_xd_curve_findings`: 0 XD-CURVE findings.
  - `test_boq_invalid_found`: BOQ-INVALID findings ≥ 70 (one per `#REF!` fact).
  - `test_speed_deviation_rule_runs`: GEO-SPEED-DEV findings count is pinned to the value observed after a manual spot-check of 5 (recorded in the test with a comment; the expected count is whatever the data gives, and the test guards regressions).
  - `test_every_finding_has_evidence`: all findings except COMP-DOCS have ≥ 1 fact id, and every fact id exists.
  - `test_preview_matches_run`: preview GEO-R-ABS at limit 230 gives after = 0; save it, run, then 0 GEO-R-ABS findings and the run records rule_version 2.
  - `test_run_under_5s`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: rule engine with merged findings and impact preview`.

### Task 8: Reviews and carry-over

**Files:** Create `rules/review.py`; wire into `engine.run_rules`. Test: `tests/test_review.py`

**Interfaces:**
- `decide(app, fingerprint, status: Literal["accepted","rejected","edited","open"], officer: str, note: str = "", edited_title=None, edited_message=None, edited_severity=None, evidence_hash: str)`: upsert into `reviews` and append to `review_history` (all decisions kept). `edited` requires an edited title or message. A blank officer → ValueError.
- `carry_over(app, run_id)`: for each finding in the run with a review on the same fingerprint, keep the status if evidence_hash is the same; otherwise set status `open` and note `evidence changed since review` (history row added).
- `review_for(app, fingerprint) -> dict|None`.

- [ ] **Step 1: Failing tests:** `test_decide_and_history`, `test_edited_requires_text`, `test_review_carry_over_and_reopen` (accept → re-run with identical data → still accepted; change a fact value in the package DB → re-run → open + note).
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5:** Commit `feat: officer reviews with carry-over`.

### Task 9: Export: observation letter and findings register

**Files:** Create `rules/export.py`; add `python-docx` to deps. Test: `tests/test_export.py`

**Interfaces:**
- `letter_docx(app, project_id, officer: str) -> bytes`: title, project header, a date, "machine-assisted review" note, then accepted/edited findings grouped by severity (Critical first), numbered `Obs. n`. Each has its title (edited if set), message, evidence references (`<file> p.<page>` or `<file> <sheet>!<cell>`), clause, suggested fix, and the officer's note.
- `register_xlsx(app, project_id) -> bytes`: one row per finding in the latest run: id, severity, rule, title, chainage, references, clause, status, officer, note.
- [ ] **Step 1: Failing tests:** accept 2 findings and reject 1 → the docx contains exactly 2 `Obs.` paragraphs and the rejected title is absent; the references include `p.` or `!`. The xlsx has all findings with status values.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5:** Commit `feat: observation letter and findings register export`.

### Task 10: Dashboard shell + Overview

**Files:** Create `web/app.py`, `web/routes_overview.py`, `web/templates/base.html`, `web/templates/overview.html`, `web/static/app.css`, `web/static/app.js`; add `python-multipart`. Modify `__main__.py` (`dashboard` command). Test: `tests/test_dash_overview.py`

**Interfaces:**
- `create_dashboard(app_db: Path, out_dir: Path) -> FastAPI`. It mounts static, includes the route modules, and **mounts part 1's viewer app at `/data`** (create_app on the current project's package DB) so `/data/render`, `/data/fact/{id}`, `/data/table/{t}`, `/data/search` work.
- Officer name: if the `officer` cookie is missing, any page shows a small name prompt (POST `/officer`).
- `/` Overview per spec §8.1. The chainage strip is an inline SVG: x = chainage scaled to the project limits, one tick per open finding colored by severity, each a link to `/findings?ch=<km>`.
- `app.js`: `data-post` buttons/forms do `fetch` POST and replace the `data-target` element with the HTML response (htmx-like, ~40 lines).
- CLI: `uv run python -m dpr_ingest dashboard [--app-db out/app.db] [--port 8800]`. On first start, if no project exists and `out/nh753b.db` exists, register it as project "NH-753B" and seed rules + run.
- [ ] **Step 1: Failing tests:** GET `/` → 200 with the severity tiles showing the right counts from the DB, an `<svg` strip, and links to `/findings`. No officer cookie → the name prompt. `/data/table/structures` → 200.
- [ ] **Step 2–4:** FAIL → implement → PASS. Manual browser check of the overview.
- [ ] **Step 5:** Commit `feat: dashboard shell and overview`.

### Task 11: Findings inbox

**Files:** Create `web/routes_findings.py`, `web/templates/findings.html`, `web/templates/_finding_detail.html`. Test: `tests/test_dash_findings.py`

**Interfaces:**
- `GET /findings?severity=&category=&rule=&doc=&status=&ch=&q=`: list (left) + detail of the first or `?id=` (right).
- `GET /findings/{id}/detail` (partial): title, severity, status badge, values vs limit, clause (+ link to source and page), suggested fix. **Evidence**: one card per fact, using `/data/render?source_id=` images for PDFs and an Excel window partial for cells, side by side.
- `POST /findings/{id}/decide` (status, note, edited_*): calls `review.decide`, returns the updated detail partial.
- J/K keyboard navigation in app.js.
- [ ] **Step 1: Failing tests:** list filtering by severity returns only those; detail for a GEO-R-ABS finding has 2 evidence images; POST accept → the detail shows "accepted by <officer>"; edit without text → 400 with a message.
- [ ] **Step 2–4:** FAIL → implement → PASS. Manual click-through.
- [ ] **Step 5:** Commit `feat: findings inbox with side-by-side evidence and review actions`.

### Task 12: Rules screen

**Files:** Create `web/routes_rules.py`, `web/templates/rules.html`, `web/templates/_rule_form.html`. Test: `tests/test_dash_rules.py`

**Interfaces:**
- `GET /rules` table (filter by category, on/off). `GET /rules/{id}` form per check type: table/field dropdowns built from `store.FLAT_TABLES`; conditions as repeatable rows.
- `POST /rules/{id}/preview` → impact partial (`engine.preview_rule`).
- `POST /rules/{id}` save → validates (Rule + validate_params + reason) → `save_rule` → `run_rules` → redirect. Invalid input → the form re-rendered with errors, nothing saved.
- `POST /rules/{id}/toggle` (needs a reason).
- `GET /rules/new` wizard (choose check type → form). `GET /rules/export.yaml`, `POST /rules/import`.
- [ ] **Step 1: Failing tests:** `test_rule_form_rejects_bad_input` (unknown field / limit "abc" / blank reason → 200 with error text, rule version unchanged); `test_edit_limit_creates_version_and_reruns` (GEO-R-ABS → 230 → version 2, 0 GEO-R-ABS findings, history shows the reason); `test_preview_partial` shows "4 → 0"; `test_new_threshold_rule` (create `GEO-R-TEST` radius ≥ 300 → findings appear); export/import round-trip.
- [ ] **Step 2–4:** FAIL → implement → PASS. Manual check of the form in the browser.
- [ ] **Step 5:** Commit `feat: rules screen with versions, impact preview and new-rule wizard`.

### Task 13: Project screen, Export screen, Search

**Files:** Create `web/routes_project.py`, `web/routes_export.py`, templates. Test: `tests/test_dash_project.py`

**Interfaces:**
- `GET /project`: current project, settings form (terrain, speeds, limits; save needs a reason), run history, switcher.
- `POST /project/upload` (zip or multiple files): saves to `out/projects/<id>/files/`, unzips safely (reject absolute paths / `..` entries), starts a background thread: `pipeline.run(...)` then `run_rules`. Progress via `GET /project/status/<job>` (JSON: stage, files done/total, error). `app.js` polls it.
- `GET /export`: buttons for the letter (.docx) and register (.xlsx) → `export.letter_docx` / `register_xlsx` downloads.
- Search: the nav link to `/data/search` (part 1).
- [ ] **Step 1: Failing tests:** upload a zip with one small PDF (Schedule D copied from the sample) → job finishes → a new project exists with its package DB, and rules ran. A zip entry with `../evil` → 400, nothing written outside. Export endpoints return docx/xlsx content types. Saving a setting without a reason → error.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: project upload, settings, export and search screens`.

### Task 14: End-to-end demo run and polish

**Files:** Modify CSS/templates as needed; `README.md` (how to run, screens, rule editing). Test: `tests/test_dash_e2e.py`

- [ ] **Step 1: Failing test** `test_e2e_demo_path`: fresh app DB → `dashboard` bootstrap registers NH-753B, seeds, runs → overview shows Critical ≥ 4 → accept one radius finding → export letter contains it → edit the rule to 230 with a reason → the finding disappears from open findings and the letter's next export (no accepted radius findings remain open in the latest run).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Manual browser walkthrough of every screen (screenshots for the demo). Write the README.
- [ ] **Step 6:** Commit `docs: dashboard README and demo path`.

---

## Not in this plan (by design)

- Login/roles, an approval workflow for rule changes.
- Chat / Q&A (part 3).
- Several projects open at once in the UI (switcher only).
- Limits for other manuals (SP:73) or terrains beyond what conditions express.
- `GEO-VC-MINLEN` limit values (seeded disabled until confirmed).
