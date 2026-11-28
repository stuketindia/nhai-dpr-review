# Part 1 — DPR Ingestion into a Standard, Source-Linked Structure

**Project:** NHAI Hackathon 8.0 entry (AI-assisted DPR review)
**Deadline:** 7 Dec 2026, 11:00 AM IST (≈8 days from 29 Nov)
**Sample data:** NH-753B, GJ/MH Border–Sagbara–Dediapada–Netrang, Design Ch. 116+670 to 172+900, 4-laning, HAM, Gujarat. Files in `data/extracted/`.
**Status:** Draft for approval

---

## 1. Why this exists

NHAI officers review DPRs by hand and by sampling. The hackathon asks for AI that checks *every* item and produces findings an officer can trust. Everything downstream (rule engine = part 2, officer search/chat = part 3, findings review screen) needs one thing first: **every fact in the DPR, pulled out of every file type, into one standard structure, with an exact pointer back to where it came from.**

Part 1 builds that structure. If part 1 is wrong, every later check is wrong, so its first priority is that **no value enters the store unless it can be traced back to the source and verified**.

## 2. Goals, non-goals, anti-goals

**Goals**
- Ingest all files in a DPR package: PDF (text and scanned), XLSX, PPTX, KMZ, images.
- Fill a fixed, typed template (section 5) for the record types the demo needs.
- Give every stored value a source: file + page + bounding box (PDFs) or file + sheet + cell (Excel).
- Mark every value with how it was obtained and whether it passed verification.
- Produce a searchable text index of all pages, for part 3 (chat).
- Report coverage: which expected documents/tables were found, which were missing or unreadable.
- Be fast enough to re-run the whole sample package in under ~15 minutes on a laptop.

**Non-goals (for the 8-day build)**
- No rule checking (that's part 2). Part 1 may only flag *reading* problems, never DPR problems.
- No UI beyond a minimal "click value → see highlighted page" viewer for debugging and the demo.
- No support for every DPR layout in India. It must work well on the NH-753B sample, and be built so new layouts can be added.
- No DWG/DXF parsing (not in the sample data).
- No model training or fine-tuning.

**Anti-goals (failures even if it "works")**
- An AI model writes a value that isn't in the source. One invented chainage destroys the pitch.
- Part 1 quietly "fixes" a DPR inconsistency (e.g. picks 30 m over 25 m). Conflicts between documents must survive into the store untouched; they are part 2's findings.
- Values without a clickable source.
- Results that change from run to run on the same input.

## 3. What the sample data actually contains (recon, 29 Nov)

| File | Format | Pages / sheets | Text layer | Notes |
|---|---|---|---|---|
| Schedule A (site) | PDF | 19 | 100% | Existing structures, culverts, utilities, toll plaza |
| Schedule B (development) | PDF | 61 | 100% | Lanes, VUP/LVUP/SVUP/PUP tables, bridges, culverts, TCS, hazardous locations |
| Schedule C (facilities) | PDF | 24 | 100% | Toll plaza, bus bays, truck lay-byes, etc. |
| Schedule D (specs) | PDF | 12 | 100% | Mostly prose |
| Draft DPR Main Report R1 | PDF | 77 | 100% | Design standards (§6.4.1), cost (§10), TCS (§15) |
| Pavement Design Report | PDF | 133 | 128/133 | 5 scanned pages |
| Traffic Survey Report | PDF | 158 | 157/158 | Many tables |
| TCS drawings | PDF A3 | 20 | 19/20 | CAD-exported |
| TCS Schedule | PDF | 5 | 100% | Chainage ranges → TCS type |
| Plan & Profile | PDF A3, 373 MB | 83 | 81/83 | CAD-exported; labels like `HIP CH. 120+927.84 KM`, `R = 360.000 m`, `Design Speed (V) = 80 km/h`, `e(%) = 7.0` are real text |
| Road Furniture drawings | PDF A3, 294 MB | 58 | 57/58 | CAD-exported |
| Curve Reports | XLSX | 10 sheets | n/a | HCR (horizontal curves), VCR (vertical), widening, K-values, e% |
| Cost Estimate R4 | XLSX | 40 sheets | n/a | RECAP (HAM/EPC), abstracts (Abs-*), measurements (Mes-*), rate analysis (RA), TCS Schedule sheet |
| PATSC presentation | PPTX | — | n/a | Committee summary |
| Alignment R11 | KMZ | — | n/a | Route geometry (KML) |

**Key consequences**
1. ~99% of pages are born-digital. Values can be **copied** from the text layer, not *read* from pixels. OCR/vision is a fallback for ~10 pages.
2. The BOQ/cost data is Excel. Arithmetic and citations (sheet!cell) are exact.
3. The same facts appear in several places, which is what part 2 will cross-check. Examples already visible:
   - TCS chainage ranges: TCS Schedule PDF ↔ Cost Estimate `TCS Schedule` sheet ↔ Schedule B §2.10 ↔ Main Report §15. Formats differ (`116+670` vs `136100`).
   - Horizontal curves: Plan & Profile drawing labels ↔ Curve Reports `HCR Data` ↔ Main Report design standards. (Early spot: HCR rows show design speed 100 km/h with 300 m radius against a 360 m minimum; a P&P sheet shows 80 km/h at R = 360 m. Part 2 material, *not* to be resolved in part 1.)
   - Structures (VUPs at 130+250, 131+300, 134+560, 1×20 m, 5.5 m clearance): Schedule B ↔ Schedule A ↔ P&P drawings ↔ cost estimate.
4. Excel quirks: trailing spaces in sheet names (`"HCR Data "`), a sheet reporting ~1M rows (formatting junk), merged headers, truncated labels.

## 4. Approaches considered

| Approach | How | Trade-off |
|---|---|---|
| **A. LLM fills the template from every page** | Parse to text, send each page/section to an LLM with the schema | Simple to build, handles any layout. But the model can transpose digits, mislabel fields, and costs scale with pages. Grounding has to be bolted on. |
| **B. Deterministic parsers per document type, LLM only where layout varies** *(recommended)* | Docling/PyMuPDF for PDF tables and text, openpyxl for Excel, regex for drawing labels. An LLM is used only to (a) map an unfamiliar table's columns to template fields and (b) pull values from prose. Every LLM output must be found verbatim in the source or it's rejected. | Exact and repeatable on this sample (which is born-digital). More code per document type. New layouts need a mapping step, which the LLM handles. |
| C. Managed service (LlamaExtract, LandingAI ADE) | Upload, get JSON with boxes | Fastest to start, but data leaves India/NHAI, cost, and weak story for a government judge. |

**Pick: B.** The sample is born-digital, so copying beats reading. The LLM's job shrinks to *understanding structure*, not *producing values*, which removes most of the hallucination risk at the source. A stays available as the fallback path for scanned pages and unknown layouts.

## 5. The standard template (what gets stored)

### 5.1 Every value is a `Fact`
```
Fact
  id
  project_id
  record_type      e.g. structure, tcs_segment, h_curve, v_curve, boq_item, design_param, cost_summary
  record_key       normalised identity, e.g. "VUP@130.250", "TCS@116.670-117.240", "HIP@120.928"
  field            e.g. span_arrangement, vertical_clearance_m, radius_m, design_speed_kmph, amount_inr
  value_raw        exactly as in source: "1 x 20", "130+250", "136100"
  value_norm       normalised: {"spans":[20.0],"count":1} / 130.250 / 136.100
  unit             m, km, kmph, %, INR, cum, ...
  source           see 5.2
  method           text_layer | excel_cell | table_parse | regex | llm_map | ocr | vision
  verification     verified | needs_check | failed   (+ reason)
  confidence       0–1
  extractor_ver    for reproducibility
```

### 5.2 Every `Fact` has a `Source`
```
Source
  file_id, file_name, doc_type (schedule_A..D, main_report, pavement_report, traffic_report,
                                tcs_drawing, tcs_schedule, plan_profile, road_furniture,
                                curve_report, cost_estimate, presentation, alignment)
  PDF:   page (1-based), bbox [x0,y0,x1,y1] in PDF points, section heading, table_id, row, col
  Excel: sheet, cell (e.g. "D14"), row header, column header
  PPTX:  slide, shape
  KMZ:   placemark / coordinate index
  text_snippet     the exact surrounding text (≤200 chars), for display and re-verification
```

### 5.3 Record types for the demo (priority order)
1. **tcs_segment**: from_ch, to_ch, length_m, tcs_code, description, lane_config, terrain. *Sources:* TCS Schedule PDF, Cost Estimate `TCS Schedule`, Schedule B §2.10, Main Report §15.
2. **structure**: type (VUP/LVUP/SVUP/PUP/VOP/flyover/major bridge/minor bridge/culvert/ROB), chainage, span_arrangement, roadway widths LHS/RHS, vertical_clearance, skew, new/widen/retain, remarks. *Sources:* Schedule A, Schedule B, Main Report, P&P drawings, cost estimate.
3. **h_curve / v_curve**: HIP/PVI chainage, radius, transition lengths, design speed, superelevation, K-value, min-radius reference. *Sources:* Curve Reports XLSX, P&P drawing labels, Main Report §6.4.1.
4. **boq_item**: sub-estimate, item no., MoRTH reference, description, quantity, unit, rate, amount. *Source:* Cost Estimate Abs-* sheets (+ Mes-* for quantities).
5. **cost_summary**: sub-estimate totals, total civil cost, HAM/EPC. *Source:* RECAP sheets, Main Report §10.
6. **design_param**: design speed, lane width, shoulder, median, etc. *Source:* Main Report §6.4.1, Schedule B §2–3.
7. **document / section / page**: inventory and coverage (below).

### 5.3a Built so rules run as plain code

**Requirement (from the user):** the template must let almost every check be written as ordinary code. Only a small, named set of checks should need AI.

What that means for the template:
- **Typed, normalised fields.** Every number a rule might use is stored as a number in a fixed unit (chainage in km as a decimal, lengths in m, speed in km/h, slopes and superelevation in %, money in INR). Strings like `"1 x 20"` are parsed into structure (`span_count = 1`, `spans_m = [20.0]`, `total_span_m = 20.0`). Rules never parse text.
- **Controlled vocabularies.** Structure type, TCS code, lane configuration, terrain, new/widen/retain and similar fields use fixed enums (`VUP`, `LVUP`, `MNB`, `MJB`, `ROB`, `BOX_CULVERT`, `PIPE_CULVERT`, ...). A mapping table turns the DPR's wording into the enum ("Minor Bridge", "MNB", "Mi.B" → `MNB`), and the raw text is kept.
- **One flat table per record type**, rebuilt from Facts, so a rule is a short query or a pandas filter:
  `structures(doc, type, ch_km, span_count, total_span_m, clearance_m, lhs_width_m, rhs_width_m, skew_deg, status, fact_ids…)`
  `tcs_segments(doc, from_km, to_km, length_m, tcs_code, lane_config, terrain, …)`
  `h_curves(doc, hip_km, radius_m, ls_in_m, ls_out_m, design_speed_kmph, e_pct, …)`
  `v_curves(doc, pvi_km, k_value, length_m, type, design_speed_kmph, …)`
  `boq_items(sub_estimate, item_no, morth_ref, unit, qty, rate, amount, …)`
  `cost_summary(sub_estimate, amount_inr, …)`, `design_params(param, value, unit, applies_from_km, applies_to_km, …)`
  Each row keeps the Fact ids, so any rule result links straight back to the highlighted source.
- **Rule-to-field check.** Every rule in part 2's library declares the fields it needs. A test fails if a rule asks for a field the template doesn't fill. This keeps the template and the rules in step.

**Example rules and the fields they use (all plain code):**

| Rule | Fields |
|---|---|
| Curve radius ≥ IRC minimum for its design speed and superelevation (IRC:73 / SP:84 table stored as data) | `h_curves.radius_m, design_speed_kmph, e_pct` |
| Every VUP in Schedule B appears in the P&P drawings within ±50 m with the same span | `structures` (two docs) + `links` |
| TCS segments cover 116.670–172.900 with no gaps or overlaps, and lengths = to − from | `tcs_segments.from_km, to_km, length_m` |
| TCS schedule PDF agrees with the cost estimate's TCS sheet | `tcs_segments` (two docs) |
| BOQ qty × rate = amount; abstracts sum to RECAP; RECAP sums to total civil cost | `boq_items`, `cost_summary` |
| Vertical clearance of VUPs ≥ 5.5 m | `structures.clearance_m` |
| K-value ≥ IRC minimum for crest/sag at the design speed | `v_curves.k_value, type, design_speed_kmph` |
| Main Report design speed agrees with Curve Report design speed for that stretch | `design_params`, `h_curves` |

**The few checks that need AI**, and how they stay controlled:
- *Prose versus numbers.* For example, the report says "all curves designed for 100 km/h", or "no ROBs on the stretch". The AI only **turns the sentence into a Fact** (`claim: design_speed_kmph = 100, applies: whole project`, with its source). The comparison itself is then normal code.
- *Matching names when there's no chainage* (e.g. a culvert identified only by its number). The AI suggests a link with a reason, and the link is labelled `method = llm_link` so the officer can see it.
- *Code clauses that are judgement calls.* For example, "adequate drainage provided". These are listed as **advisory** and are never pass/fail. The AI quotes the relevant passages and the clause, and the officer decides.

The rule: AI may **produce Facts or suggest links**, both of which go through the same verification. Only code decides pass or fail.

### 5.4 Coverage record
For each project: which expected documents were found (checked against a list based on NHAI's DPR-stage checklist), which tables were found per document, pages that could not be read, and counts of facts by verification status. This is part 1's own "what's missing" at the *file and table* level. Missing *items* (e.g. a structure with no GAD) is part 2.

### 5.5 Search chunks (for part 3)
Every page's text in chunks, each with file, page, bbox, section heading, and any chainages found in it (normalised), so search can filter by chainage.

## 6. Pipeline

```
upload/folder
  → 1. Inventory      hash, file type, page count, text-layer check per page, page size/rotation
  → 2. Classify       doc_type from filename + first-page text (rules; LLM only if unsure)
  → 3. Parse          PDF text pages  → PyMuPDF words+boxes; Docling for tables
                      PDF scanned     → OCR (Docling's OCR or PaddleOCR) with boxes
                      Drawings        → PyMuPDF words+boxes, regex label patterns per drawing type
                      XLSX            → openpyxl, values + formulas, trimmed to used range
                      PPTX / KMZ      → python-pptx / KML parse
  → 4. Map            table → record_type + column→field mapping
                      (known layouts: hand-written mappers; unknown: LLM proposes mapping,
                       stored and reused)
  → 5. Extract        rows/labels → Facts with value_raw + Source
  → 6. Normalise      chainages, units, span strings, Indian number formats
  → 7. Verify         see section 7
  → 8. Store          SQLite + search index
  → 9. Report         coverage + "needs_check" list
```

Tables spanning pages are joined using repeated headers. Repeated page headers/footers (e.g. the project title line on every schedule page) are stripped before mapping.

## 7. Verification (the anti-hallucination layer)

A Fact is **verified** only if all applicable checks pass:
1. **Text check** (PDF text layer): `value_raw` occurs inside the Source bbox on that page. If not, `failed`.
2. **Cell check** (Excel): the cell at `sheet!cell` holds `value_raw`.
3. **LLM-output check**: any value an LLM returned must pass check 1 or 2. LLM values that fail are discarded, not stored.
4. **Double read** (OCR/vision only): two independent reads agree, or `needs_check`.
5. **Plausibility**: chainage within 116+670 – 172+900 (project limits read from Schedule A/B), spans 1–200 m, clearance 2–10 m, etc. Out of range is `needs_check`, never auto-corrected.
6. **Internal arithmetic** (Excel): quantity × rate = amount, and subtotals add up. Mismatches are recorded as `needs_check` *reading* flags only if the mismatch suggests a parsing error (e.g. column shift); genuine DPR arithmetic errors are left for part 2.

Rule: part 1 never changes a value to make documents agree.

**Exception-handling agent (stretch, day 4+):** facts marked `needs_check` become tickets. A small agent may re-crop, re-OCR, check neighbouring pages, or re-run table parsing, but may only choose between values it found in the source, logs every attempt, and stops after 3 tries. Unresolved tickets go to the officer.

## 8. Click-to-source

- PDF: render with PDF.js (react-pdf-highlighter) or, for the first demo, PyMuPDF renders the page as PNG with the bbox drawn. Click a Fact → open page → highlight.
- Excel: show the sheet around the cell with the cell highlighted (HTML table render).
- Two-source view: for a pair of Facts (used later by part 2's findings), show both sources side by side.

## 9. Tech choices

| Need | Choice | Why |
|---|---|---|
| Language | Python 3.12 via `uv` | System Python is 3.9, too old for Docling |
| PDF words + boxes | PyMuPDF | Exact text with coordinates; handles 300+ MB drawing PDFs page by page |
| PDF tables | Docling (TableFormer) | Best open-source table structure; MIT |
| OCR (few pages) | Docling OCR; PaddleOCR-VL if poor | Only ~10 pages need it |
| Excel | openpyxl | Values *and* formulas, exact cells |
| PPTX / KMZ | python-pptx / zipfile + lxml | Simple |
| Schema | Pydantic | Typed template, validation |
| LLM | **Gemini via API** (user has a key), behind a provider interface so a local model (e.g. Qwen2.5-VL via Ollama) can be swapped in | Good at table mapping and vision; swap story for data-residency question |
| Store | SQLite (+ FTS5 for keyword search; vectors added in part 3) | Zero setup, portable demo; schema kept Postgres-compatible |
| Viewer | Small FastAPI app + HTML; React later if time | Fast to build |

## 10. Accuracy measurement (feeds deliverable #4)

Hand-label a gold set from the sample: ~40 structures (Schedule B), all TCS segments (~50), ~40 horizontal curves, ~40 BOQ lines. Report precision/recall per record type and method, plus how many errors verification caught. Re-run after every change.

## 11. Build order (part 1 share of the 8 days)

1. Day 1: inventory, classify, Excel parsers (Curve Reports, Cost Estimate TCS/RECAP/Abs-*), Fact/Source schema, SQLite.
2. Day 2: PDF tables for Schedule B structures + TCS Schedule PDF; chainage/unit normalisation; text-check verification.
3. Day 3: P&P drawing label extraction (curves, chainages); Main Report design params; click-to-source viewer; gold set + first accuracy numbers.
4. Day 4 (overlaps part 2 start): OCR fallback, coverage report, exception agent if time.

## 12. Decisions taken by the author (please confirm)

- **Approach B** (parsers first, LLM only for structure mapping and prose).
- **Gemini API** as the default LLM (confirmed by user), swappable. Key read from `GEMINI_API_KEY`, never committed.
- **SQLite** for the demo instead of Postgres/Supabase.
- **Demo scope** limited to the 6 record types in 5.3, NH-753B layouts first.
- **Raw values kept** alongside normalised ones, so the officer always sees exactly what the DPR said.

## 12a. Calls made after builder review (author's calls, please check)

1. **Identity and matching.** Part 1 stores **one Fact set per mention**, keyed within its own document (`record_key` = doc + type + raw chainage, e.g. `schedB:VUP@130+250`). Matching mentions across documents happens in a separate **link step** at the end of part 1. It writes a `links` table (mention A ↔ mention B, match score, chainage difference, reason). It **never merges or edits Facts**, so a 130+250 vs 130+245 difference stays visible to part 2. Matching uses type + chainage tolerance (default ±50 m, configurable) + structure number when present.
2. **Chainage systems.** Every chainage Fact carries `chainage_system`: `design` | `existing` | `unknown`. It comes from column headers ("Existing Ch", "Design Chainage") or the document type. Excel chainages in metres (`136100`) are normalised to km (136.100), and the raw value is kept. The project-limit plausibility check applies only to `design` chainages. Existing↔design conversion is out of scope for part 1 unless a conversion table turns up in the DPR. If it does, it is stored as data, not computed.
3. **Derived and multi-part values.** Allowed, with `method = derived` or `method = joined`:
   - `derived` (e.g. length = to − from) stores the input Fact ids and the formula. It is verified only if all inputs are verified.
   - `joined` (a value split across lines/cells/pages) stores a **list** of Sources (multiple bboxes). The text check passes if each part is found in its own bbox.
   - A derived value never replaces a stated one. If the DPR states the length *and* it can be derived, both are stored, and part 2 compares them.
4. **Interface to part 2.** Part 2 reads the same SQLite database through a small Python repository module (`store.py`: `facts(record_type, ...)`, `links(...)`, `sources(fact_id)`). The schema is frozen at the end of day 2. After that, changes are additive only.
5. **Expected-documents checklist.** Written by the builder from the DPR-stage deliverables listed in the MoRTH/NHAI DPR consultancy contract template (Inception, Feasibility, DPR, Technical Schedules A–D, TCS, P&P, BOQ/estimate, reports). Stored as a YAML file and cited in the documentation.
6. **Speed and the demo.** The full run is done ahead of time and cached (per-page parse results keyed by file hash). The live demo re-runs a single document (e.g. Schedule B) to show the pipeline working. Docling runs only on pages where PyMuPDF finds tables. Drawings use PyMuPDF only. No hard 15-minute requirement.

## 13. Left to the builder

- Exact regex patterns for drawing labels, table column mappings per schedule.
- Chunk size for search.
- Folder/module layout, test framework, logging.
- Whether Docling or PyMuPDF `find_tables` gives cleaner Schedule B tables (try both on day 2, keep the better).
