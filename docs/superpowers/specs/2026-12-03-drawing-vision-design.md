# Drawing vision: signs read from the road furniture drawings by shape and colour

**Date:** 3 Dec 2026. **Asked for:** computer vision on the drawings now, not in Phase 3 ("we have to have this too", then "do it"). The user opted out of questions, so every choice below is mine (Claude's) and can be changed.

## What we found in NH-753B

- **Road Furniture Drawing:** 58 vector sheets, each over a satellite photo.
  - The signs are drawn as coloured shapes, not as text. A sheet's text layer has the chainages, curve tables and labels, but nothing that says "chevron" or "warning sign".
  - The shapes are cut into hundreds of small vector slivers each, and are drawn rotated to follow the road.
  - With the photo removed, the signs are clean on white:
    - **chevron boards:** yellow and black, about 9 × 13 pt;
    - **object hazard markers:** yellow and black stripes;
    - **warning triangles** with a red border;
    - **red-ringed circles:** speed limits, no parking, height limits;
    - **STOP octagons** and **km stones**.
- **The cost workbook has a sign schedule**, a sheet with the headers "Road Signs" and "Number". It has one section per category, each ending in a "Total:" row (a SUM formula):

  | Category | Total in "Number" |
  |---|---|
  | I. Mandatory/Regulatory | 509 |
  | II. Cautionary/Warning | 635 |
  | III. Chevron Signs | 550 |
  | IV. Object Hazard Marker Sign | 492 |

- **What the count found:** 770 chevrons drawn (each counted once on its own sheet, after both reads), against 550 priced.

## Design

### `parsers/symbols.py` (new)

- **`render_clean(page, dpi)`**
  - Copies the page into a scratch document, deletes its raster images and renders it as RGB.
  - Rotation is kept. Pixels map back to unrotated PDF points through `page.derotation_matrix`, the same space the text layer uses.
- **`detect(rgb) -> list[Symbol]`**: classifies with numpy only; no new dependency.
  - Colour masks: yellow, red, black.
  - Connected components, from a run-length union-find.
  - Yellow is dilated by 3 px before grouping, so a chevron's two yellow halves join.
- **Classes and features.** The features don't change with rotation. A class not listed here is not counted.

  | Kind | How it is told apart |
  |---|---|
  | `chevron` | Yellow and black. Elongation (square root of the covariance eigenvalue ratio) between 1.3 and 1.8. At least 18 % black inside the box. |
  | `hazard_marker` | Yellow and black. Elongation 3 or more. |
  | `red_triangle` | A red outline whose largest radius, taken in 72 angular sectors, has 3 peaks and a coefficient of variation over 0.12. |
  | `red_ring` | A hollow red outline (fill 0.6 or less) whose radius profile has a coefficient of variation under 0.06. |

  Anything else of sign size is `unclassified`. It is counted and reported, never silently dropped.
- **Size limits** are in points, not pixels, so they hold at any resolution. They are written once, as constants with their reason (sign size on a 1:2500 A3 sheet).

### Read twice, counted once (added while building)

- **Read twice.** Each page is rendered at 150 and at 200 dpi. A sign is kept only if the same kind is found at the same place in both renders. Without this, 18 of about 2,010 signs failed the verifier's own re-detection.
- **Counted once.** Neighbouring furniture sheets overlap at their ends: sheet 11 (125+000 to 126+000) also draws the first chevrons of sheet 12.
  - A sign's chainage is projected onto the line between the two nearest 100 m chainage labels ("125+900", "126+000"), so a sign beyond the last label gets a chainage beyond it.
  - The sign counts only on the sheet whose title range holds that chainage.
  - On the sample the same sign gets the same estimate on both sheets, to the metre.
- **Speed.** Rendering a vector furniture sheet takes about 0.65 s and detection 0.05 s. Pages are therefore rendered in parallel (up to 8 processes), in the parser and in the verifier. The cold build of the sample stays at about 6 minutes (376 s).

### Facts

- **One record per detected sign:** `drawn_sign`, keyed `<file>:p<page>:<kind>#<n>`.
  - Field `kind`; `value_raw` is the kind word.
  - Source: page plus `bbox` in PDF points.
  - Method: the new `Method.symbol`.
- **One record per kind per document:** `sign_count`, keyed `<file>:SIGN#<kind>`.
  - Fields `kind`, `name` and `count`, `Method.derived`; the inputs are every sign of that kind.
  - An `unclassified` count is kept as well.
- **Workbook:** `sign_count` records `<file>:SIGNS#<kind>`.
  - Fields `kind`, `name` and `count`, with `Method.excel_cell` on the section's "Total:" cell.
  - The section is chosen by its heading: "Chevron" → chevron, "Hazard Marker" → hazard_marker, "Cautionary" or "Warning" → red_triangle, "Mandatory" or "Regulatory" → red_ring.
  - The sheet and columns are found by their header words, never by name.

### Verification at source (`verify.py`)

`Method.symbol` is checked by **re-detecting** the sign from a fresh, independent render:
- a different resolution: 200 dpi against the parser's 150;
- clipped to the cited box plus a margin.

A component of the same kind must sit in the cited box. If none does, the fact is `failed` and never stored.

### Link and rule

- **Link:** `sign_count` (a flat table `sign_counts`) is linked by `kind` through `_kind_pairs`.
- **Rule `SIGN-DRAWN-PRICED`:**
  - a `match` from road_furniture to cost_estimate on `count`, tolerance 0;
  - severity Major, category Road furniture;
  - `confidence_cap: orange`.
  - **Why orange:** the categories are wide. A schedule section can count both directions or several sizes, and red rings include speed limits and no-parking signs alike, so the officer judges.
- **Clause:** NHAI Works Manual 3.10.1.2 (q), (u): BOQ consistent with the drawings (checklist S3, V7). Signs as per IRC:67, TOR 4.12.8 (checklist L2, L5).
- **Message:** "Chevron signs: the road furniture drawings show 853 (found by shape and colour; 160 symbols unclassified); the cost estimate's sign schedule prices 550."

## Honest limits

- Only the four kinds above are recognised. The pictogram inside a triangle or ring (which warning, which speed) is not read, apart from what the text layer already gives.
- The detector expects signs drawn in standard colours on a vector drawing. A scanned drawing would need other thresholds.
- Two touching symbols (a chevron against a hazard bar) can merge into one `unclassified` blob. They are counted as unclassified, not guessed.
- Counts are compared only as totals for the whole document, not by chainage.

## Generality

Nothing in the code names NH-753B: no sheet name, page, colour sample or chainage. The colours are the standard sign colours (yellow, red, black). Sizes are physical sizes in points.

## Tests (real sample)

- **Hand-checked page:** on one sheet I counted the signs by eye. The detector's chevron count on that sheet is equal, and each kind is found at the boxes I checked.
- **Every detected sign verifies** (`verify_all`). A fact pointing at an empty area fails.
- **Workbook totals** are read from the "Total:" cells: chevron 550, hazard marker 492, cautionary 635, mandatory 509.
- **Synthetic:** a drawn count and a priced count linked by kind give an orange finding through `SIGN-DRAWN-PRICED`.
