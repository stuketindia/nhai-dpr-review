# Part 1 — DPR Ingestion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn every file in the NH-753B DPR package into source-linked, verified Facts in SQLite, plus flat rule-ready tables, a search-chunk table, a coverage report and a click-to-source viewer.

**Architecture:** Deterministic parsers per document type (PyMuPDF for PDF words/tables/drawing labels, openpyxl for Excel) emit `Fact`s, each with a `Source` (page+bbox or sheet!cell). A verifier re-checks every value against its source before storing. Gemini is used only to turn prose sentences into Facts and to OCR the few scanned pages, and its outputs go through the same verifier. A link step matches mentions across documents without changing any Fact.

**Tech Stack:** Python 3.12 (uv), PyMuPDF, openpyxl, pydantic v2, python-pptx, lxml, PyYAML, google-genai, FastAPI + uvicorn, pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-part1-dpr-ingestion-design.md`

## Global Constraints

- Python 3.12 via `uv` (system Python 3.9 is too old). All commands run as `uv run ...`.
- No Fact is stored without at least one `Source`. Rejected values are logged, never stored.
- Part 1 never changes a value to make documents agree; conflicting mentions are all kept.
- `value_raw` is kept exactly as in the source alongside `value_norm`.
- Units: chainage km (float, 3 dp), lengths m, speed km/h, superelevation %, money INR.
- Project limits: design chainage 116.670 to 172.900 km (plausibility check, `design` chainages only).
- Cross-document link tolerance default ±50 m (0.050 km), configurable.
- Gemini key read only from env `GEMINI_API_KEY`; never written to files or logs. Model name from env `GEMINI_MODEL`, default `gemini-2.5-flash`.
- Every pipeline step works with no key set: LLM steps are skipped and recorded in coverage.
- Schema (Task 3) is frozen after Task 8; later changes are additive only.
- Sample data lives in `data/extracted/` and is not committed (`.gitignore`). Tests that need it use the `sample` fixture and skip if it's absent.

## Review Focus

1. **Chainage spelled differently** (`130+250`, `117+295.16m`, `136100`, `Km 12.450`, `12.450 km`): all normalise to the same km float; anything unparseable becomes `needs_check`, never a crash or a silent 0. → Task 2 test `test_chainage_variants`.
2. **"Nil" tables** (Schedule B §2.9.1 VOP says `Nil`): zero structure records, not a record called "Nil". → Task 8 test `test_nil_table_yields_no_rows`.
3. **Tables continuing over pages with repeated headers**: header rows never become data rows; rows are not duplicated. → Task 8 test `test_multipage_join_no_header_rows`.
4. **Excel junk** (sheet name with trailing space `"HCR Data "`, a sheet reporting ~1M rows, `Item No. 3.3` sub-rows between BOQ items): sheets found by stripped name, reading stops at the last row with a value in column A, sub-rows attach to the item above instead of becoming items. → Task 6 test `test_sheet_lookup_strips_names`, Task 7 test `test_item_ref_subrow_attaches`.
5. **No Gemini key / API error**: deterministic parsers still run, LLM steps are reported as skipped, and the run exits 0. → Task 10 test `test_no_key_skips_llm`, Task 12 test `test_pipeline_runs_without_key`.

---

## File Structure

```
pyproject.toml                  deps, pytest config
.gitignore                      data/, out/, .env
src/dpr_ingest/
  models.py                     Source, Fact, enums (Method, Verification, ChainageSystem, StructureType, DocType)
  normalize.py                  chainage, numbers-with-units, span strings, vocab mapping
  vocab.yaml                    DPR wording → StructureType / TCS codes
  store.py                      SQLite schema, add_fact, query helpers, flat tables
  verify.py                     text-in-bbox, excel cell, plausibility
  inventory.py                  file inventory + doc_type classification
  parsers/
    excel_curves.py             Curve Reports → h_curve, v_curve Facts
    excel_cost.py               Cost Estimate → tcs_segment, boq_item, cost_summary Facts
    pdf_tables.py               generic header-mapped table extraction; TCS Schedule PDF; Schedule A/B structures
    pdf_drawings.py             Plan & Profile labels → h_curve Facts
    pdf_text.py                 page text → search chunks (with chainages found)
    other.py                    PPTX slides + KMZ → chunks / alignment points
  llm.py                        provider interface, Gemini impl, claim extraction, vision OCR
  link.py                       cross-document mention linking
  coverage.py + expected_docs.yaml
  pipeline.py                   run(folder, db) + CLI
  viewer/app.py                 FastAPI click-to-source
  eval/gold.py                  gold template generator + scorer
tests/ (one file per module, conftest.py with `sample` fixture)
```

---

### Task 1: Project setup and core models

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/dpr_ingest/__init__.py`, `src/dpr_ingest/models.py`, `tests/conftest.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces:
  - `DocType` (str Enum): `schedule_a, schedule_b, schedule_c, schedule_d, main_report, pavement_report, traffic_report, tcs_drawing, tcs_schedule, plan_profile, road_furniture, curve_report, cost_estimate, presentation, alignment, unknown`
  - `Method` (str Enum): `text_layer, excel_cell, table_parse, regex, llm_map, llm_claim, llm_link, ocr, vision, derived, joined`
  - `Verification` (str Enum): `verified, needs_check, failed`
  - `ChainageSystem` (str Enum): `design, existing, unknown`
  - `StructureType` (str Enum): `VOP, VUP, LVUP, SVUP, PUP, FLYOVER, MJB, MNB, ROB, BOX_CULVERT, PIPE_CULVERT, SLAB_CULVERT, OTHER`
  - `Source(BaseModel)`: `file_id: str, file_name: str, doc_type: DocType, page: int|None, bbox: tuple[float,float,float,float]|None, sheet: str|None, cell: str|None, slide: int|None, section: str|None, table_id: str|None, row: int|None, col: int|None, text_snippet: str = ""`
  - `Fact(BaseModel)`: `record_type: str, record_key: str, field: str, value_raw: str, value_norm: float|int|str|list|dict|None, unit: str|None, sources: list[Source]` (min length 1), `method: Method, verification: Verification = needs_check, reason: str = "", confidence: float = 1.0, chainage_system: ChainageSystem|None = None, inputs: list[int] = [], extractor_ver: str`
  - `tests/conftest.py`: fixture `sample` → `Path("data/extracted")`, `pytest.skip` if missing; helper `find(sample, glob) -> Path`.

- [ ] **Step 1:** `git init`; write `pyproject.toml` (requires-python `>=3.12`, deps listed in Tech Stack, `[tool.pytest.ini_options] pythonpath=["src"]`), `.gitignore` (`data/`, `out/`, `.env`, `__pycache__/`). Run `uv sync`. Expected: installs without error.
- [ ] **Step 2: Write failing tests** in `tests/test_models.py`:
  - `test_fact_requires_source`: `Fact(..., sources=[])` raises `ValidationError`.
  - `test_fact_roundtrip_json`: a Fact with one PDF Source (`page=11, bbox=(84.7,285.8,127.5,299.0)`) survives `model_dump_json` → `model_validate_json` unchanged.
- [ ] **Step 3:** Run `uv run pytest tests/test_models.py -v`. Expected: FAIL (import error).
- [ ] **Step 4:** Implement `models.py` (`sources: list[Source] = Field(min_length=1)`).
- [ ] **Step 5:** Run tests. Expected: PASS.
- [ ] **Step 6:** Commit `feat: project setup and core Fact/Source models`.

---

### Task 2: Normalisation and vocabulary

**Files:**
- Create: `src/dpr_ingest/normalize.py`, `src/dpr_ingest/vocab.yaml`
- Test: `tests/test_normalize.py`

**Interfaces:**
- Produces:
  - `parse_chainage(raw: str|float|int) -> float|None`: km, 3 dp. Rules: `"130+250"`→130.25; `"117+295.16m"`→117.29516 rounded to 117.295; integer-like ≥ 1000 with no `+` (e.g. `136100`, `"136100"`)→ metres → 136.1; `"Km 12.450"`, `"12.450 km"`, `"Ch. 12+450"`→12.45; unparseable → `None`.
  - `parse_quantity(raw: str|float|int) -> tuple[float|None, str|None]`: strips units: `"300.000m"`→(300.0,"m"); `"100 km/h"`→(100.0,"km/h"); `"7.0"`→(7.0,None); `"1,23,456.50"`→(123456.5,None); `"-"`, `""`, `"Nil"`→(None,None).
  - `parse_spans(raw: str) -> dict|None`: `"1 x 20"`→`{"span_count":1,"spans_m":[20.0],"total_span_m":20.0}`; `"3 x 10 + 1 x 12.5"`→count 4, total 42.5; `"2x30.0"` accepted; unparseable → None.
  - `map_structure_type(raw: str) -> StructureType`: via `vocab.yaml` keyword list (case-insensitive, longest match first): e.g. `"Vehicle Underpass"/"VUP"`→VUP, `"Light Vehicle Underpass"/"LVUP"`→LVUP, `"Minor Bridge"/"MNB"`→MNB, `"Major Bridge"/"MJB"`→MJB, `"Box Culvert"`→BOX_CULVERT, `"Pipe Culvert"/"RCC pipe"`→PIPE_CULVERT, `"Cattle/ Pedestrian Underpass"/"PUP"`→PUP; else OTHER.
  - `is_nil(raw: str) -> bool`: `"Nil"`, `"NIL"`, `"-"`, `"N.A."`, `"Deleted"`.

- [ ] **Step 1: Write failing tests**:
  - `test_chainage_variants`: assert each mapping above, plus `parse_chainage("abc") is None` and `parse_chainage("") is None`.
  - `test_quantity_units`, `test_spans`, `test_structure_vocab` (assert `map_structure_type("Light Vehicle Underpass") == LVUP`, not VUP), `test_is_nil`.
- [ ] **Step 2:** Run `uv run pytest tests/test_normalize.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Indian digit grouping: strip commas before float.
- [ ] **Step 4:** Run tests. Expected: PASS.
- [ ] **Step 5:** Commit `feat: chainage, unit, span and vocabulary normalisation`.

---

### Task 3: SQLite store and rule-ready flat tables

**Files:**
- Create: `src/dpr_ingest/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: `Fact`, `Source` (Task 1).
- Produces:
  - `Store(path: str|Path)`; `.init_schema()` creates tables `files(file_id PK, path, name, doc_type, sha256, pages, text_pages, notes)`, `facts(id PK, record_type, record_key, field, value_raw, value_norm_json, unit, method, verification, reason, confidence, chainage_system, inputs_json, extractor_ver, doc_type)`, `sources(id PK, fact_id FK, file_id, page, x0,y0,x1,y1, sheet, cell, slide, section, table_id, row, col, text_snippet)`, `links(id PK, fact_key_a, fact_key_b, record_type, score, delta_km, method, reason)`, `chunks(id PK, file_id, page, x0,y0,x1,y1, section, text, chainages_json)` + `chunks_fts` (FTS5 on text), `rejections(id PK, file_id, field, value_raw, reason, payload_json)`, `run_log(id PK, step, status, detail)`.
  - `.add_fact(f: Fact) -> int` (inserts fact + sources), `.reject(file_id, field, value_raw, reason, payload: dict)`, `.add_chunk(...)`, `.add_link(...)`, `.log(step, status, detail)`.
  - `.facts(record_type: str|None=None, **filters) -> list[dict]`, `.sources(fact_id: int) -> list[dict]`.
  - `.build_flat_tables()`: pivots facts by `(doc_type, record_type, record_key)` into tables `structures, tcs_segments, h_curves, v_curves, boq_items, cost_summary, design_params`. Column lists exactly as spec §5.3a, plus `doc_type`, `record_key`, `fact_ids_json`, `min_verification` (worst of the row's facts). Uses `value_norm`; text columns use `value_raw`.

- [ ] **Step 1: Write failing tests** (tmp_path DB):
  - `test_add_and_read_fact`: add a VUP Fact with 2 Sources; `.sources(id)` returns 2 rows with bbox intact.
  - `test_flat_structures`: add facts `ch_km=130.25`, `total_span_m=20.0`, `clearance_m=5.5` for key `schedB:VUP@130+250` (one `needs_check`); `build_flat_tables()`; `SELECT * FROM structures` gives one row with those values and `min_verification='needs_check'`.
  - `test_fts_search`: add chunk text `"VUP at 130+250"`; FTS query `130+250` (quoted) returns it.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement with stdlib `sqlite3`; JSON columns via `json.dumps`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: SQLite store, sources, links, chunks and flat rule tables`.

---

### Task 4: Verifier

**Files:**
- Create: `src/dpr_ingest/verify.py`
- Test: `tests/test_verify.py`

**Interfaces:**
- Consumes: `Fact`, `Source`, `parse_chainage`.
- Produces: `verify(f: Fact, ctx: VerifyContext) -> Fact` (returns copy with `verification`, `reason`). `VerifyContext` holds an open-document cache: `pdf(path) -> pymupdf.Document`, `xlsx(path) -> openpyxl.Workbook` (data_only), `file_path(file_id) -> Path`, and `limits=(116.670, 172.900)`.
  Checks, in order; first failure decides:
  1. PDF source with bbox: words from `page.get_text("words", clip=bbox expanded by 2pt)` joined with spaces, whitespace-collapsed, must contain `value_raw` whitespace-collapsed. Fail → `failed`, reason `text_not_in_bbox`.
  2. Excel source: `str(cell.value).strip() == value_raw.strip()` (numbers compared as floats with 1e-9 tolerance). Fail → `failed`, `cell_mismatch`.
  3. `joined`: each Source checked against its own part (parts = `value_raw.split(" | ")`, same order as sources).
  4. `derived`: verified iff all `inputs` facts are verified (caller passes their statuses in `ctx.input_status`).
  5. Plausibility (only when the check above passed): chainage fields with `chainage_system=design` outside limits → `needs_check`, `out_of_project_limits`; `total_span_m` not in [1,200], `clearance_m` not in [2,10], `radius_m` not in [15, 20000], `design_speed_kmph` not in {20,30,40,50,60,65,80,100,120} → `needs_check`, `implausible_<field>`.
  6. Methods `ocr`/`vision` without a matching second read → `needs_check`, `single_read`.
  Otherwise `verified`.

- [ ] **Step 1: Write failing tests** (use the sample):
  - `test_text_in_bbox_pass`: Schedule B page 11, `value_raw="130+250"`, bbox `(84.74,285.76,127.46,299.04)` → `verified`.
  - `test_text_in_bbox_fail`: same bbox, `value_raw="130+520"` → `failed`, `text_not_in_bbox`.
  - `test_excel_cell`: Curve Reports sheet `"HCR Data "` cell `J3`, `value_raw="8696.348m"` → verified; `"8696.384m"` → failed.
  - `test_plausibility_limits`: verified-text fact with `field="ch_km"`, `value_norm=180.0`, `chainage_system=design` → `needs_check`; same with `existing` → verified.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: source verifier (bbox text, excel cell, plausibility)`.

---

### Task 5: Inventory and classification

**Files:**
- Create: `src/dpr_ingest/inventory.py`
- Test: `tests/test_inventory.py`

**Interfaces:**
- Produces: `FileInfo(file_id: str (first 12 hex of sha256), path: Path, name, ext, doc_type: DocType, pages: int|None, text_pages: list[int], scanned_pages: list[int], sheets: list[str]|None)`; `scan(folder: Path) -> list[FileInfo]`; `classify(name: str, first_page_text: str) -> DocType`.
  Filename rules (case-insensitive, first match): `schedule a`→A, `schedule b`→B, `schedule c`→C, `schedule d`→D, `tcs schedule`→tcs_schedule, `tcs`→tcs_drawing, `plan & profile`→plan_profile, `road furniture`→road_furniture, `curve report`→curve_report, `cost estimate`→cost_estimate, `main report`→main_report, `pavement`→pavement_report, `traffic`→traffic_report, `.pptx`→presentation, `.kmz`→alignment; else `unknown`. A text page = ≥ 50 non-space chars. Large PDFs are opened once; no page rendering.

- [ ] **Step 1: Write failing test** `test_scan_sample`: `scan(sample)` returns 15 files; Schedule B has `pages=61`, `scanned_pages==[]`; Pavement report has 5 scanned pages; Curve Reports `sheets` contains `"HCR Data "`; no file is `unknown`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS (the two 300 MB PDFs must finish; budget < 60 s).
- [ ] **Step 5:** Commit `feat: file inventory and doc-type classification`.

---

### Task 6: Curve Reports parser (Excel)

**Files:**
- Create: `src/dpr_ingest/parsers/__init__.py`, `src/dpr_ingest/parsers/excel_curves.py`, `src/dpr_ingest/parsers/excel_util.py`
- Test: `tests/test_excel_curves.py`

**Interfaces:**
- Consumes: `FileInfo`, `Fact`, `Source`, `parse_chainage`, `parse_quantity`.
- Produces:
  - `excel_util.get_sheet(wb, name: str)` (matches on `.strip().lower()`), `excel_util.rows(ws, header_row: int, stop_col: str="A") -> Iterator[tuple[int, dict[str, Cell]]]` (dict keyed by header text, stops at first fully empty row after ≥1 data row, never iterates past 5000 rows).
  - `parse_curve_report(fi: FileInfo) -> list[Fact]`.
  - `HCR Data ` (header row 1): rows with `Type == "Curve"` → record_type `h_curve`, key `curve_report:HC#<No.>`, fields: `start_km` (Start Station), `end_km` (End Station), `radius_m` (Radius col J), `min_radius_m` (col K), `min_radius_ref` (col L, text), `design_speed_kmph` (M), `length_m` (G). `chainage_system=design` on chainage fields. Method `excel_cell`, one Source per cell with `sheet`, `cell`, column header in `section`.
  - `VCR DATA` (header row 1): rows with `Profile Curve Type` in {Crest, Sag} → `v_curve`, key `curve_report:VC#<No.>`, fields `pvi_km`, `type`, `length_m`, `k_value`, `design_speed_kmph`, `min_k_stopping`.

- [ ] **Step 1: Write failing tests**:
  - `test_sheet_lookup_strips_names`: `get_sheet(wb, "HCR Data")` returns the sheet named `"HCR Data "`.
  - `test_hcr_first_curve`: facts for key `curve_report:HC#2` include `radius_m` raw `"8696.348m"` norm 8696.348, `min_radius_m` 360.0, `design_speed_kmph` 100.0, `start_km` 117.295; their Source cell for radius is `J3`.
  - `test_vcr_first_curve`: `curve_report:VC#2` → `type="Crest"`, `k_value=135.0`, `pvi_km=117.09` (from `117+089.59m`, rounded 117.090).
  - `test_no_line_rows`: no `h_curve` facts come from `Type == "Line"` rows.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Note: column G (`Length`) for curves holds the **radius parameter** in this file (`300.000m`) while J holds `Radius` 8696.348m. Store both as found (`param_length_m` from G, `radius_m` from J). Do not reinterpret; part 2 decides what they mean.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: curve report parser (HCR/VCR)`.

---

### Task 7: Cost Estimate parser (Excel)

**Files:**
- Create: `src/dpr_ingest/parsers/excel_cost.py`
- Test: `tests/test_excel_cost.py`

**Interfaces:**
- Consumes: `excel_util`, normalisers, models.
- Produces: `parse_cost_estimate(fi: FileInfo) -> list[Fact]`:
  - `TCS Schedule` sheet, header rows 4–5, data from row 7: `tcs_segment`, key `cost:TCS#<Sr>`, fields `from_km` (B), `to_km` (C), `length_m` (D), `tcs_code` (E), `lane_config` (F, raw), `terrain` (G).
  - Every sheet whose stripped name starts with `Abs-` or `ABS` (header row = the row whose column A is `Sr. No.`): rows with numeric column A → `boq_item`, key `cost:<sheet>#<Sr>`, fields `qty` (B), `unit` (C), `morth_ref` (D), `description` (E), `rate` (F), `amount` (H). Rows with empty A and text in E starting `Item No.` → attach as field `item_ref` to the previous item.
  - `RECAP (HAM)` and `RECAP (EPC)`: rows with A numeric → `cost_summary`, key `cost:<sheet>#<Sr>`, fields `label` (B), `amount_inr` (C). Row with B starting `Total Civil Cost:` → key `cost:<sheet>#total_civil`, `amount_inr` (C).
  - Empty cells produce no Fact (absence ≠ zero). Cells holding `0` do produce a Fact with 0.

- [ ] **Step 1: Write failing tests**:
  - `test_tcs_sheet_first_row`: `cost:TCS#1` has `from_km=136.1`, `to_km=138.1`, `length_m=2000`, `tcs_code="TCS-1"`, source cells B7/C7/D7/E7.
  - `test_abs_first_item`: `cost:Abs-MCW(Wid)#1` has `rate=41599`, `unit="Hectare"`, `morth_ref="2.3 (ii) A"`, `amount=0`; `#2` has no `qty` fact (B7 empty).
  - `test_item_ref_subrow_attaches`: `cost:Abs-MCW(Wid)#2` has `item_ref="Item No. 3.3"` (from E8) and there is no item key built from row 8.
  - `test_recap_total`: `cost:RECAP (HAM)#total_civil` `amount_inr` ≈ 7900795909.5087 (cell C21).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: cost estimate parser (TCS sheet, abstracts, recap)`.

---

### Task 8: PDF tables — TCS Schedule and Schedule A/B structures

**Files:**
- Create: `src/dpr_ingest/parsers/pdf_tables.py`, `src/dpr_ingest/parsers/table_headers.yaml`
- Test: `tests/test_pdf_tables.py`

**Interfaces:**
- Consumes: models, normalisers, `map_structure_type`.
- Produces:
  - `extract_tables(doc, page_no: int) -> list[RawTable]` where `RawTable(page:int, bbox, header: list[str], rows: list[list[Cell]])`, `Cell(text:str, bbox)`. Uses `page.find_tables()`. Header = leading rows until the first row whose first non-empty cell is an integer; multi-row header cells are joined top-down with spaces (`"Design Chaina ge (Km)"` → whitespace and broken words normalised to `"design chainage (km)"`). Cell bboxes come from `table.rows[i].cells[j]`.
  - `join_continuations(tables: list[RawTable]) -> list[RawTable]`: a table on page n+1 whose normalised header equals the previous table's header (or which has no header and the same column count, starting at the top of the page) is appended; repeated header rows are dropped.
  - `map_columns(header: list[str]) -> dict[int, str]`: keyword matching from `table_headers.yaml`: `design chainage`→`ch_km` (system design), `existing ch`→`ch_km` (system existing), `chainage` alone→`ch_km` (unknown), `span arrangement`→`span_arrangement`, `vertical clearance`→`clearance_m`, `lhs roadway`→`lhs_width_m`, `rhs roadway`→`rhs_width_m`, `skew`→`skew_deg`, `remarks`→`remarks`, `from`→`from_km`, `to`→`to_km`, `length`→`length_m`, `tcs`→`tcs_code`, `description`→`description`. Unmapped columns are kept as `col_<i>` raw facts.
  - `section_for(doc, page_no, y) -> str`: nearest heading above the table (regex `^\d+(\.\d+){0,3}\.?\s+[A-Z]` on page text lines).
  - `parse_tcs_schedule_pdf(fi) -> list[Fact]`: key `tcs_pdf:TCS#<Sr>`.
  - `parse_schedule_structures(fi) -> list[Fact]`: for Schedule A and B, every table under a heading that `map_structure_type` maps to a type other than OTHER; key `<doctype>:<TYPE>@<raw chainage>`; facts per mapped column; `span_arrangement` also yields derived `span_count`, `total_span_m` (method `derived`, inputs = the span fact). A table whose only data cell is Nil (`is_nil`) yields nothing.
  - All facts: method `table_parse`, Source with page, cell bbox, section, table_id `p<page>_t<n>`, row, col.

- [ ] **Step 1: Write failing tests**:
  - `test_tcs_pdf_first_row`: `tcs_pdf:TCS#1` → `from_km=116.67`, `to_km=117.24`, `length_m=570`, `tcs_code="TCS-1"`; total TCS rows across the 5 pages ≥ 28 and the first `from_km` of row n+1 equals `to_km` of row n for rows 1–5 (sanity on join, not a DPR rule).
  - `test_schedule_b_vups`: Schedule B yields keys `schedule_b:VUP@130+250`, `schedule_b:VUP@131+300`, `schedule_b:VUP@134+560`, each with `total_span_m=20.0`, `clearance_m=5.5`, `ch_km` with `chainage_system=design`, section text containing `Vehicle Underpasses`.
  - `test_nil_table_yields_no_rows`: no `schedule_b:VOP@*` keys.
  - `test_multipage_join_no_header_rows`: no fact in Schedule B has `value_raw` in {"Sr.", "Sr. No.", "Design Chainage (Km)"}; no duplicate `record_key`+`field` pairs.
  - `test_all_pdf_table_facts_verify`: run `verify` on every fact from both functions; ≥ 98% `verified`, none `failed` with reason other than `text_not_in_bbox`. Print the failures.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. If `find_tables` misses a table on a landscape page, fall back to Docling for that page only (add `docling` dep then; skip if not needed).
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: PDF table extraction for TCS schedule and Schedule A/B structures`. **Schema frozen after this task.**

---

### Task 9: Plan & Profile drawing labels

**Files:**
- Create: `src/dpr_ingest/parsers/pdf_drawings.py`
- Test: `tests/test_pdf_drawings.py`

**Interfaces:**
- Produces: `parse_plan_profile(fi) -> list[Fact]`. Per page, find words with `page.get_text("words")`, rebuild lines (same `block_no, line_no`), and match:
  - `HIP CH\.\s*([\d+.]+)\s*KM` → anchor; label block = lines within 120 pt vertically and 200 pt horizontally of the anchor in the same text block group.
  - In the block: `R\s*=\s*([\d.]+)\s*m` → `radius_m`; `Lc\s*=` → `curve_length_m`; `Ls1\s*=` / `Ls2\s*=` → `ls_in_m` / `ls_out_m`; `Design Speed \(V\)\s*=\s*(\d+)\s*km/h` → `design_speed_kmph`; `e\(%\)\s*=\s*([\d.]+)` → `e_pct`; `Δ\s*=` → `deflection` (raw).
  - Key `plan_profile:HIP@<raw chainage>`; `hip_km` field from the anchor; Source bbox = union of the matched words' boxes; method `regex`.
  - If the same HIP appears on two pages (sheet overlap), both mentions are kept with different `table_id` (`p<page>`).
- [ ] **Step 1: Write failing test** `test_pp_page6_curve`: facts for `plan_profile:HIP@120+927.84` include `radius_m=360.0`, `design_speed_kmph=80`, `e_pct=7.0`, `ls_in_m=130.0`, all on page 6, all `verified` by `verify`.
- [ ] **Step 2:** `test_pp_counts`: whole file gives ≥ 30 distinct HIP keys; every `radius_m` fact's key also has a `hip_km` fact.
- [ ] **Step 3:** Run. Expected: FAIL.
- [ ] **Step 4:** Implement. Process page by page and close the document at the end (373 MB file).
- [ ] **Step 5:** Run. Expected: PASS.
- [ ] **Step 6:** Commit `feat: plan & profile curve label extraction`.

---

### Task 10: Text chunks, Gemini provider, prose claims, scanned pages

**Files:**
- Create: `src/dpr_ingest/parsers/pdf_text.py`, `src/dpr_ingest/parsers/other.py`, `src/dpr_ingest/llm.py`
- Test: `tests/test_pdf_text.py`, `tests/test_llm.py`

**Interfaces:**
- Produces:
  - `pdf_text.chunks(fi) -> Iterator[Chunk]`: `Chunk(file_id, page, bbox, section, text, chainages: list[float])`, one chunk per text block group of ≤ 1200 chars; chainages found with regex `\b\d{2,3}\+\d{3}(\.\d+)?\b` and normalised. Skips repeated page header lines (lines that appear on > 50% of the document's pages).
  - `other.pptx_chunks(fi)`, `other.kmz_points(fi) -> list[tuple[float,float]]` (stored as one chunk with point count; geometry kept for later).
  - `llm.LLM` protocol: `extract_claims(text: str, schema_hint: str) -> list[dict]`, `ocr_page(png: bytes) -> str`. `GeminiLLM` uses `google-genai`, JSON mode, temperature 0. `get_llm() -> LLM|None` returns None when `GEMINI_API_KEY` is unset.
  - `llm.claims_to_facts(chunk: Chunk, claims: list[dict], fi) -> list[Fact]`: each claim `{field, value_raw, unit, applies_from, applies_to}` → Fact `record_type=design_param`, method `llm_claim`, Source = the chunk's page; bbox narrowed with `page.search_for(value_raw, clip=chunk.bbox)`; **if not found, the claim goes to `rejections`, not facts**.
  - Prose targets (main report only, to keep LLM calls small): sections whose heading matches `Design Standards|Design Speed|Carriageway|Typical Cross Section|Project Cost`. Allowed `field` values: `design_speed_kmph, lane_width_m, carriageway_width_m, paved_shoulder_m, median_width_m, row_width_m, total_project_cost_cr, project_length_km`.
  - Scanned pages (from inventory): render at 200 dpi, `ocr_page` twice; if the two texts' normalised similarity ≥ 0.98 store chunk with method `vision`, else store first text with `needs_check`. No Facts are extracted from scanned pages.
- [ ] **Step 1: Write failing tests**:
  - `test_chunks_have_chainages` (sample): Schedule B page 11 chunks include one whose `chainages` contains 130.25.
  - `test_no_key_skips_llm` (monkeypatch env without key): `get_llm()` is None.
  - `test_claim_not_in_source_rejected`: fake LLM returns `{"field":"design_speed_kmph","value_raw":"120"}` for a chunk whose text lacks "120" → 0 facts, 1 rejection.
  - `test_claim_in_source_kept`: fake LLM returns a value present in the chunk → 1 Fact with a bbox inside the chunk bbox.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS. Then one manual live call: `GEMINI_API_KEY=... uv run python -m dpr_ingest.llm --smoke` prints the claims from Main Report §6.4.1. Expected: at least `design_speed_kmph` found, every claim kept or rejected with reason.
- [ ] **Step 5:** Commit `feat: search chunks, Gemini claims with verbatim check, scanned-page OCR`.

---

### Task 11: Cross-document link step

**Files:**
- Create: `src/dpr_ingest/link.py`
- Test: `tests/test_link.py`

**Interfaces:**
- Consumes: `Store` flat tables.
- Produces: `link_all(store, tol_km: float = 0.050) -> int` (number of links). Pairs, by record type:
  - `structures` across doc_types: same `type`, `|ch_km_a − ch_km_b| ≤ tol`; score `1 − delta/tol`; reason `"type+chainage"`. Only `design`↔`design` or either `unknown`; `existing` chainages are not linked by distance (reason recorded in `run_log`).
  - `tcs_segments` across docs: overlap of [from,to] ≥ 50% of the shorter segment; score = overlap fraction.
  - `h_curves` (curve_report start/end vs plan_profile hip): HIP inside [start_km − tol, end_km + tol].
  - Each mention links to at most its best match per other doc (ties → keep all, reason `ambiguous`).
  - Never writes to `facts`.
- [ ] **Step 1: Write failing tests** (synthetic store): two VUPs at 130.250 and 130.245 in different docs → 1 link, `delta_km=0.005`; VUP vs PUP at the same chainage → no link; facts table row count unchanged after `link_all`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: cross-document mention linking`.

---

### Task 12: Coverage report and pipeline CLI

**Files:**
- Create: `src/dpr_ingest/coverage.py`, `src/dpr_ingest/expected_docs.yaml`, `src/dpr_ingest/pipeline.py`, `src/dpr_ingest/__main__.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Produces:
  - `expected_docs.yaml`: list of `{doc_type, required: bool, source_note}` covering Schedules A–D, main report, TCS drawings + schedule, plan & profile, cost estimate/BOQ, pavement report, traffic report, curve report, alignment (source_note: "MoRTH/NHAI DPR consultancy contract — DPR-stage deliverables").
  - `coverage(store) -> dict`: `{"documents": [{doc_type, found, files}], "missing_required": [...], "unreadable_pages": [{file, page}], "facts_by_status": {record_type: {verified, needs_check, failed}}, "rejections": n, "llm": "used"|"skipped_no_key"}`; also written to `out/coverage.json` and `out/coverage.md`.
  - `run(folder: Path, db: Path, use_llm: bool = True) -> dict`: inventory → parsers by doc_type → verify every fact (failed facts go to `rejections` *and* stay out of `facts`) → store → chunks → claims → `build_flat_tables` → `link_all` → coverage. Caches per-file parser output in `out/cache/<file_id>.json`; re-runs skip unchanged files.
  - CLI: `uv run python -m dpr_ingest run data/extracted --db out/nh753b.db [--no-llm]`.
- [ ] **Step 1: Write failing test** `test_pipeline_runs_without_key` (sample, env without key, tmp db): `run(...)` returns coverage with `llm == "skipped_no_key"`, `missing_required == []`, `structures` table has ≥ 3 rows, `h_curves` ≥ 30, `tcs_segments` ≥ 28, `boq_items` ≥ 20, and `facts` has zero rows with `verification='failed'`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS. Then full run with key; record wall time in `out/coverage.md`.
- [ ] **Step 5:** Commit `feat: pipeline CLI and coverage report`.

---

### Task 13: Click-to-source viewer

**Files:**
- Create: `src/dpr_ingest/viewer/app.py`, `src/dpr_ingest/viewer/templates/index.html`
- Test: `tests/test_viewer.py`

**Interfaces:**
- Consumes: `Store`.
- Produces: FastAPI app `create_app(db: Path, data: Path)`:
  - `GET /` table browser: pick flat table → rows; each value is a link to `/fact/{id}`; colour badge by verification (green verified, amber needs_check).
  - `GET /fact/{id}`: shows value_raw, value_norm, method, verification, reason, and each Source rendered:
    - PDF: `GET /render?file_id&page&x0&y0&x1&y1` → PNG at 150 dpi with a yellow translucent rectangle over the bbox (PyMuPDF `page.get_pixmap` after `add_highlight_annot` on an in-memory copy).
    - Excel: HTML table of the sheet window ±8 rows/±4 cols around the cell, target cell highlighted.
  - `GET /compare?a={id}&b={id}`: two sources side by side (used later by part 2 findings).
  - Run: `uv run python -m dpr_ingest view --db out/nh753b.db`.
- [ ] **Step 1: Write failing tests** (TestClient, sample): `/render` for Schedule B p11 bbox around `130+250` returns `image/png`, size > 10 KB; `/fact/<id of cost:TCS#1 from_km>` HTML contains `B7` and `136100`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS. Manually open the viewer in the browser and click 5 values from 5 different file types.
- [ ] **Step 5:** Commit `feat: click-to-source viewer`.

---

### Task 14: Gold set template and accuracy scorer

**Files:**
- Create: `src/dpr_ingest/eval/gold.py`
- Test: `tests/test_gold.py`

**Interfaces:**
- Produces:
  - `make_template(out: Path)`: writes `out/gold_template.xlsx` with one blank row per item to label, columns `set, file, page_or_cell, record_key_hint, field, correct_value, labeller, note`. Sets (spec §10): (1) Schedule B §2.9 underpasses + §7 bridges — every row, fields type/ch/span/clearance/LHS/RHS; (2) TCS Schedule PDF — every row, fields from/to/length/tcs_code; (3) Plan & Profile pages 2–11 — every HIP label, fields hip/R/V/e; (4) Cost Estimate `Abs-MCW(Wid)` rows 1–30 + `RECAP (HAM)` rows 4–21. `record_key_hint` and page are filled; `correct_value` is left blank.
  - `score(gold: Path, db: Path) -> dict`: per set and field: `labelled, extracted, correct, wrong, missed, wrong_caught_by_verify` (wrong value whose fact is `needs_check`), precision, recall. Comparison on normalised values (chainage to 0.001 km, numbers to 1e-6 relative). Writes `out/accuracy.md`.
- [ ] **Step 1: Write failing tests**: template has 4 sets and no `correct_value` filled; `score` on a 3-row synthetic gold (1 correct, 1 wrong-but-needs_check, 1 missed) gives precision 0.5, recall 1/3, `wrong_caught_by_verify=1`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS. Generate the template and hand it to the labeller.
- [ ] **Step 5:** Commit `feat: gold-set template and accuracy scorer`.

---

### Task 15: Exception-handling agent (re-read tickets)

**Files:**
- Create: `src/dpr_ingest/agent/tickets.py`, `src/dpr_ingest/agent/tools.py`, `src/dpr_ingest/agent/runner.py`
- Modify: `src/dpr_ingest/store.py` (additive: tables `tickets`, `ticket_attempts`; column `facts.superseded_by INTEGER NULL`), `src/dpr_ingest/pipeline.py` (run agent after verify, before flat tables), `src/dpr_ingest/viewer/app.py` (ticket page)
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: `Store`, `verify`, `VerifyContext`, `LLM` (optional), parsers' page-level functions.
- Produces:
  - `tickets.open_tickets(store) -> list[Ticket]`: one ticket per fact with `verification='needs_check'` and reason in `{text_not_in_bbox_near, single_read, implausible_*, table_shape}` **and** per rejection with reason `text_not_in_bbox`. **Not** for `out_of_project_limits` or any reason that describes the DPR's content rather than our reading (those stay as-is for part 2). `Ticket(id, fact_id|None, rejection_id|None, file_id, page|sheet, bbox|cell, field, value_raw, reason)`.
  - `tools.py`, each returning `list[Candidate]` where `Candidate(cand_id: str, value_raw: str, source: Source, method: Method, evidence: str)`:
    - `reread_bbox(t, pad_pt: float)`: words in the bbox expanded by `pad_pt` (8, then 20).
    - `reparse_table(t, strategy: str)`: re-run `find_tables(strategy=...)` (`"lines"`, `"text"`) on that page and return the cell at the same row/column header.
    - `neighbour_pages(t)`: same table header on page ±1 (continuations).
    - `crop_vision(t, llm)`: render bbox+20pt at 300 dpi, `llm.ocr_page` twice, candidate only if both reads agree.
    - `excel_neighbours(t)`: the cell and its 8 neighbours (catches column shifts).
  - `runner.resolve(t: Ticket, store, ctx, llm: LLM|None, max_attempts: int = 3) -> Resolution`: 
    - With `llm`: Gemini function-calling loop. The model sees the ticket and the tool list, calls tools, and must finish with `choose(cand_id)` or `give_up(reason)`. `choose` with an id that no tool returned is refused, and that refusal counts as an attempt.
    - Without `llm`: fixed order `reread_bbox(8) → reparse_table("text") → neighbour_pages`, accepting the first candidate that passes `verify`.
    - A chosen candidate becomes a **new Fact** (same record_key/field, the candidate's Source and method, `reason="agent:ticket#<id>"`) that must pass `verify`. The old fact gets `superseded_by = new_id` and is never deleted or edited otherwise.
    - Every tool call, its arguments, candidates and the model's stated reason are written to `ticket_attempts`. After `max_attempts` with no verified choice → ticket `unresolved` (goes to the officer).
  - Viewer: `GET /ticket/{id}` shows the original source, each attempt with its candidates, and the outcome.
- [ ] **Step 1: Write failing tests**:
  - `test_agent_fixes_tight_bbox`: store a Schedule B fact `130+250` with its bbox shrunk by 6 pt (fails the text check → `needs_check`, `text_not_in_bbox_near`); `resolve` without llm → resolved, new fact `verified`, old fact `superseded_by` set, ≥ 1 attempt logged.
  - `test_agent_cannot_invent`: fake LLM that calls `choose("made-up")` three times → ticket `unresolved`, no new fact, 3 attempts logged.
  - `test_agent_ignores_dpr_issues`: a fact with reason `out_of_project_limits` gets no ticket.
  - `test_agent_never_edits_old_fact`: after resolution, the old fact's `value_raw`, `value_norm`, `verification` are byte-identical to before.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. (Verifier tweak: when the text check fails but the value is found within bbox+20 pt, use reason `text_not_in_bbox_near` and status `needs_check` instead of `failed`, so the agent gets a ticket.)
- [ ] **Step 4:** Run. Expected: PASS. Full pipeline run: report tickets opened/resolved/unresolved in `out/coverage.md`.
- [ ] **Step 5:** Commit `feat: exception-handling agent for re-read tickets`.

---

## Not in this plan (by design)

- Structures from P&P drawings and Main Report tables, Schedule C facilities, Road Furniture drawings: same mapper pattern as Tasks 8–9; add after the demo path works.
- `design_params` from Schedule B §2–3 tables (only Main Report prose is covered, by Task 10).
- Rule engine (part 2), chat (part 3), vectors.
