# DPR review checklist (highway DPRs, NHAI)

**What this is:** every check an NHAI officer (or peer reviewer) is expected to make on a highway Detailed Project Report, collected from the official documents below. Each row names its source. The last two columns say whether our tool covers it today and whether it could.

**Date:** 1 Dec 2026.

## Sources

| Code | Document | Where in it |
|---|---|---|
| **WM** | NHAI Works Manual 2006, [nhai.gov.in](https://nhai.gov.in/nhai/sites/default/files/2023-06/NHAI_Works_Manual_2006.pdf) | §3.10.1.2, items (a)–(u): the indicative checklist for scrutiny of a DPR in NHAI |
| **TOR** | NHAI RFP for DPR consultancy, Appendix I Terms of Reference, [nhai.gov.in](https://nhai.gov.in/nhai/Doc/16june17/RFP_%20DPR%20Consultancy%20Services_NHAI%20.pdf) | the clause given, e.g. TOR 4.11.3.1 |
| **S1–S6** | Same RFP, Appendix VII "DPR Checklist" (pavements), pp. 207–237 | S1 Inception, S2 Feasibility, S3 LA & Clearances I, S4 DPR, S5 Technical Schedules, S6 LA & Clearances II; item number given |
| **ST** | Same RFP, Appendix VII Annexure III (structures such as ROB/RUB), pp. 238–266 | item number given |
| **SP19** | IRC:SP:19-2001, Manual for Survey, Investigation and Preparation of Road Projects, [law.resource.org](https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.019.2001.pdf) | Appendix 9, "Check list of items for Detailed Project Report"; Appendix 10 (lab tests) |
| **SP84** | IRC:SP:84-2019, Manual of Specifications & Standards for Four Laning | the clause given |
| **IRC37 / IRC64 / IRC108 / SP23** | Pavement design, capacity, traffic forecasting, vertical curves | the clause given |
| **PATSC** | What the PATSC appraisal presentation puts before the committee (the NH-753B deck in the package shows the format) | slide number |

## How to read the last two columns

**Tool now:**
- **Auto `ID`**: our tool checks it today (rule id in the catalogue).
- **Manual `ID`**: listed in the tool, but the officer does it.
- **No**: not in the tool yet.

**Can the tool do it?**
- **Yes**: the answer is in the DPR's own numbers, tables or text.
- **Partly**: the tool can check that it is present and consistent; whether it is *right* needs an engineer.
- **Judgement**: an officer's decision (is it sensible, is it justified). The tool can only show the evidence.
- **Needs doc**: the document that holds the answer is not in the NH-753B package we have (for example the Materials Report or the EIA). The tool can do it once that document is given.
- **Outside DPR**: needs site visits, other agencies' records or approvals that are not part of the DPR.

## Honest limits of this list

1. There is no single official list of every check. NHAI's own manual calls its list "indicative" (WM §3.10.1.2). This list joins the five official sources above, so it is close to complete for what is written down. It cannot include an officer's personal habits.
2. The RFP used here is one NHAI DPR consultancy RFP (2017 format). Newer RFPs follow the same six stages; individual projects can add items.
3. IRC:SP:19 used here is the 2001 edition, because that is the one freely published. The 2020 revision exists (the NH-753B Main Report cites it); its appendix may differ.
4. IRC:SP:84 and IRC:SP:87 have many more numeric standards than are listed in section E. Section E lists the ones we have read and coded, plus the ones the TOR names. The rest of SP:84 still has to be read clause by clause.

---

## A. Completeness and process

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| A1 | All reports and documents required by the TOR have been furnished | WM (a); TOR 10.7 | Auto `COMP-DOCS` | Yes |
| A2 | The DPR has these volumes: I Main Report (with Executive Summary, EIA, and data appendix), II Design Report (Part I road and pavement, Part II bridges, tunnels, CD), III Materials Report, IV Environmental Assessment with EMP and RAP, V Technical Specifications, VI Rate Analysis, VII Cost Estimates, VIII BOQ, IX Drawings | TOR 10.7 (3) | Auto `COMP-DOCS` (only the volumes in its list) | Yes |
| A3 | A Drainage Design Report and an Engineering Report are submitted | TOR 10.7 (1) | Auto `COMP-REPORTS` (separate report presence) | Yes |
| A4 | The sub-soil exploration report is an appendix to the Design Report | TOR 10.7 (3)(ii) | AI `AI-A4` (appendix and contents); report presence: Auto `COMP-REPORTS` | Yes |
| A5 | Field data and design input data are in a separate appendix volume to the Main Report | TOR 10.7 (3)(i) | AI `AI-A5` (separate field and design data volume); volume presence: Auto `COMP-REPORTS` | Yes |
| A6 | Reports and drawings are submitted separately for each traffic-homogeneous link | TOR 9.1 | AI `AI-A6` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| A7 | Analysis and designs are based on primary surveys done in this assignment; sources of other data are stated | TOR 9.1 | AI `AI-A7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| A8 | Quality Assurance Plan covering surveys, traffic, materials, pavement, structures, environment, economics, drawings; approved before field work | TOR 4.6; S1-8.1 to 8.11 | AI `AI-A8`; Auto `HAS-A8` (quality assurance plan stated) | Needs doc (inception stage) |
| A9 | Inception report: project appreciation, ToR gap review, start and end location agreed with client, methodology, manning schedule, data formats, draft design standards | S1-1 to 10 | AI `AI-A9`; Auto `HAS-A9` (inception report stated) | Needs doc (inception stage) |
| A10 | Each stage report "fulfils project objectives and scope as per RFP" | S1-10.2, S2-21.2, S3-11.2, S4-9.1, S6-11.2 | AI `AI-A10` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| A11 | Each stage report "reviewed for errors and omissions" | S1-10.3, S2-21.3, S3-11.3, S4-9.2, S6-11.3 | AI `AI-A11` (review record in each report); every Auto rule is itself an error check | Partly |
| A12 | A compliance report answers every client observation on the previous submission | S1-10.4, S2-21.4, S3-11.4, S4-9.3, S6-11.4 | AI `AI-A12`; Auto `HAS-A12` (compliance report on client observations stated) | Needs doc |
| A13 | Peer review done for major projects; proof consultant for major bridges and complex structures | WM §3.8.1 | AI `AI-A13`; Auto `HAS-A13` (peer review or proof consultant stated) | Outside DPR |
| A14 | Development plans of local bodies taken into account and shown in reports and drawings | TOR 4.2; S1-7 | AI `AI-A14` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| A15 | Tie-in with ongoing or sanctioned works of MoRTH, NHAI and other agencies | TOR 4.1 (xxiv) | AI `AI-A15` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| A16 | Ongoing/sanctioned adjacent works and the preceding package are consistent (e.g. toll spacing, carriageway) | PATSC slides 3, 24 | AI `AI-A16` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| A17 | All work as per the latest MoRTH circulars, IRC and BIS; codes cited are current editions | TOR 4.5 | Auto `DS-CODES` (IRC:37, SP:84 only) | Yes, once the code list is extended |
| A18 | All notations, abbreviations and symbols are consistent across reports and drawings | TOR 4.5 (2) | AI `AI-A18` (drawn symbols need an engineer) | Partly |
| A19 | Values the tool could not read are listed for the officer | — (tool's own honesty check) | Auto `DQ-UNREAD`, Manual `DOC-PICTURES` | Yes |

## B. Project description and existing road

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| B1 | Name of work, scope, authority and plan provision | SP19 App. 9 1.1 (i)–(ii) | AI `AI-B1` (all four stated); statement presence: Auto `COMP-DESCRIPTION` | Yes (presence) |
| B2 | History, geography, climate; necessity of the project | SP19 App. 9 1.1 (iii)–(iv) | AI `AI-B2` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| B3 | Economic profile of the region and of the project influence area, last 10 years | S2-4.1, 4.2; SP19 App. 9 1.1 (v) | AI `AI-B3` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| B4 | Start and end chainage, villages and districts; location on state and district maps | S1-2.4 to 2.6 | AI `AI-B4` (villages, districts, maps); Auto `COMP-LOCATION`, `LIMITS-MATCH` (statements and title ranges) | Yes (presence and match with Schedule A) |
| B5 | Project length stated equals end chainage minus start chainage, in every document | PATSC slide 2, 15 | Auto `SEC-LENGTH`, `LEN-MR-PATSC`, `LEN-MR`, `LEN-RANGE`, `LEN-TCS`, `LEN-CE` (stated lengths vs each document's chainage range, the TCS schedule and the cost estimate's TCS schedule) | Yes, extend to project length across documents |
| B6 | Existing lanes, pavement type, existing ROW, number and location of major and minor bridges, level crossings, ROB/RUB | S1-2.9 to 2.13 | AI `AI-B6` (bridge and crossing locations); Auto `COMP-EXISTING`, `EXIST-ROW-LEN` | Yes |
| B7 | Road inventory every 500 m and at each change: carriageway width and surfacing, shoulder type and width | TOR 4.11.3.1 (iii), (iv) | AI `AI-B7`; Auto `HAS-B7` (road inventory survey stated) | Needs doc (inventory appendix) |
| B8 | Land use every km; terrain; water bodies at every occurrence; embankment height or cut depth every 200 m | TOR 4.11.3.1 (i), (ii), (ix), (x) | AI `AI-B8` | Needs doc |
| B9 | Inventory lists ROW width, culverts and bridges (type, size, spans, location), roadside trees, utilities, drainage, design speed of existing road | TOR 4.11.3.1 (xi)–(xvi) | AI `AI-B9`; Auto `HAS-B9` (road inventory survey stated) | Needs doc |
| B10 | Geometric features of the existing road: design speed, sight distance, horizontal and vertical alignment, embankment height | S4-4.1 | AI `AI-B10` | Needs doc |
| B11 | Geology (map, seismicity) and climate (temperature, rainfall, wind) | S2-7.4, 7.5; S4-4.6, 4.7 | AI `AI-B11` (map and measurements); Auto `COMP-GEO-CLIMATE`, `COMP-WIND` (statement presence) | Yes (presence) |
| B12 | Land-use map along the alignment (agriculture, habitation, forest) and map of existing structures (huts, buildings, temples, public buildings) | S4-4.8, 4.9 | AI `AI-B12` (land-use and existing-structures maps); Auto `DRAW-PLANS` (a land-use map in the package) | Partly |
| B13 | Schedule A land-use stretches have no gaps or overlaps | SP84 / Schedule A format | Auto `LANDUSE-GAP` | Yes |
| B14 | Built-up locations named anywhere fall inside a built-up land-use stretch | Schedule A, B | Auto `BUILTUP-LISTED` | Yes |
| B15 | Accident data compiled by type and frequency; black spots identified with causes and remedies | TOR 4.12.3 (3) | AI `AI-B15` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| B16 | Site photographs of the alignment | S1-2.7 | AI `AI-B16` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |

## C. Traffic surveys and forecast

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| C1 | Classified volume counts: at least 3 stations, 7 days continuous, direction-wise | TOR 4.9.1, 4.9.2 (4); S2-6.1, S4-5.1 | Auto `TRF-TVC-STATIONS`, `TRF-TVC-DAYS`, `TRF-ADT-ARITH`, `TRF-DIRECTION` (station count, 7 days, ADT arithmetic, direction-wise counts stated) | Yes (station count and survey dates are in the Traffic Report) |
| C2 | Count stations placed so the data are representative; homogeneous sections identified | WM (c); PATSC slide 6 | Manual `TRF-SURVEY` | Judgement |
| C3 | Counts use IHMCL (FASTag) data where the RFP asks for it | S2-6.1, S4-5.1 | AI `AI-C3` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| C4 | Origin–destination and commodity survey: at least 2 stations; trip matrices per vehicle type; diversion potential | TOR 4.9.1, 4.9.4; S2-6.6 | AI `AI-C4` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| C5 | Axle load survey: at least 2 stations, by axle configuration; VDF per truck type derived from it | TOR 4.9.1, 4.9.5; S2-6.10 | Auto `TRF-AXLE-STATIONS`, `TRF-AXLE-DAYS`, `VDF-SURVEY-MATCH`, `TRF-AXLE-CONFIG` (stations, duration, survey VDF, results by axle configuration) | Yes (VDF in the MSA table vs the axle load results) |
| C6 | Turning movement counts at all major intersections (IRC:SP:41) | TOR 4.9.1; S2-6.8 | AI `AI-C6` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| C7 | Speed and delay study (IRC:102) | S2-6.7, S4-5.7 | AI `AI-C7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| C8 | Pedestrian and animal cross-traffic counts at major habitations | TOR 4.9.1, 4.9.7 | AI `AI-C8` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| C9 | Truck terminal needs assessed | TOR 4.9.8 | AI `AI-C9` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| C10 | Level crossings analysed for ROB/RUB (TVU) | S2-6.9, S4-5.9; ST-1.4 | Auto `TRF-TVU` (a TVU for each level crossing with an LC number; a stated 'no railway crossing' passes) | Yes, where TVU is given |
| C11 | Growth rates per vehicle class from past trends, population, per-capita income, elasticity; source of elasticity stated | TOR 4.10 (1), (2); IRC108 | AI `AI-C11` (with GEMINI_API_KEY; orange at best, quotes verified on the page); Manual `TRF-GROWTH` stays | Judgement |
| C12 | Growth rate for commercial vehicles not below 5 % | IRC37 cl. 4.2.2 | Auto `PAV-GROWTH-MIN` | Yes |
| C13 | Traffic projected for 20 years; current and projected PCU and TVU | S2-6.3 to 6.5; S4-5.3 to 5.5 | Auto `TRF-HORIZON`, `TRF-PCU-PROJ` (20-year projection; PCU for every projected year); TVU: `TRF-TVU` | Yes |
| C14 | PCU projection totals equal the sum of the classes | arithmetic | Auto `TRF-PCU-TOTAL` | Yes |
| C15 | Traffic capacity and level of service of the existing road and of the improved road over the horizon; widening justified | TOR 4.12.3 (6); IRC64 cl. 11 | Auto `TRF-CAPACITY` | Yes |
| C16 | Base-year traffic is the same in the Traffic Report, Main Report, Pavement Report and PATSC | PATSC slide 8 | AI `AI-C16` (Pavement Report vs Traffic Report); Auto `TRF-BASE-SURVEY`, `TRF-BASE-PCU` (presentation vs survey, Main Report vs presentation) | Yes |
| C17 | Traffic surveys monitored and reviewed by the client | S2-6.12, S4-5.12 | AI `AI-C17` | Outside DPR |

## D. Topographic survey and alignment

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| D1 | Survey accuracy: ground 2 cm horizontal and vertical, more than 50 points per m²; aerial 5 cm, more than 10 points per m² | TOR 4.11.2 (2) | AI `AI-D1` | Needs doc (survey report) |
| D2 | Check points: at least 25, or one every 4 km | TOR 4.11.2 | AI `AI-D2` | Needs doc |
| D3 | Survey corridor wide enough: 30 m beyond the toe/edge, 100 m either side of centre line for new alignments | TOR 4.11.2 (4) | AI `AI-D3` | Needs doc |
| D4 | Benchmarks tied to GTS every 250 m on RCC pillars | TOR 4.11.2 (ii) | AI `AI-D4` (250 m spacing, RCC pillars, GTS); Auto `DRAW-BM` (benchmarks shown at all) | Partly (BMs on P&P drawings) |
| D5 | Boundary pillars every 50 m on realignments and bypasses | TOR 4.11.2 (iii) | AI `AI-D5` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| D6 | L-section every 1 m along the final centre line, plus curve points, streams, intersections | TOR 4.11.2.1 (i) | AI `AI-D6` | Needs doc |
| D7 | Cross-sections every 1 m (50 m at feasibility stage; 25 m on hill roads) and closer on curves | TOR 4.11.2.1 (ii); hill supplement | AI `AI-D7`; Auto `HAS-D7` (cross-section interval stated) | Needs doc |
| D8 | All physical features mapped: buildings, monuments, burial and cremation grounds, places of worship, railways, water bodies, mains, sewers, pipelines, trees over 0.3 m girth, poles, OFC | TOR 4.11.2.2; WM (k) | Auto `DRAW-FEATURES` (trees, buildings, overhead and underground utilities in the P&P text and legend; orange) | Partly |
| D9 | Alignment options: at least two alternatives with map, length, land, cost; recommended one justified | S2-16.1 to 16.6; WM (e) | AI `AI-D9` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| D10 | Bypass and realignment proposals based on ground reconnaissance and meeting design standards | WM (e); TOR 4.11 (iv) | AI `AI-D10` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| D11 | Strip plan: centre line, existing and proposed ROW, land ownership, widening side (left, right, symmetric) agreed with State PWD | TOR 10.4; S2-15.1 to 15.6 | AI `AI-D11` (contents and agreement); Auto `DRAW-PLANS` (a strip plan in the package) | Partly |
| D12 | Coordinates of BMs, reference pillars, HIPs and VIPs on a common datum (GTS) shown on drawings | TOR 10.7 (3)(ix) | AI `AI-D12` (coordinates of each point); Auto `DRAW-BM` (a datum stated on the P&P) | Partly |
| D13 | Alignment KMZ agrees with the P&P chainages and curve data | — (consistency) | Auto `LEN-KMZ` (length the KMZ chainage markers span); marker spacing switched off `KMZ-MARKERS` (limits to confirm) | Yes |

## E. Geometric design (IRC:SP:84 for four-laning)

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| E1 | Design standards for the project are stated and conform to the codes | WM (d); TOR 4.12.2 | AI `AI-E1` (standards table and codes); Auto `DS-SPEED`, `DS-CODES` | Partly |
| E2 | Horizontal curve radius not below the absolute minimum | SP84 Table 2.6 | Auto `GEO-R-ABS` | Yes |
| E3 | Radius below desirable minimum only where listed as a deviation | SP84 Table 2.6 | Auto `GEO-R-DES` | Yes |
| E4 | Curves designed below ruling speed are listed as deviations | SP84 §2 | Auto `GEO-SPEED-DEV` | Yes |
| E5 | Curve design speed not below the project's stated minimum | Main Report vs curve report | Auto `DS-SPEED` | Yes |
| E6 | Superelevation not above 7 %; above 5 % only on sharp curves | SP84 §2 | Auto `GEO-E-MAX`, `GEO-E-5` | Yes |
| E7 | Extra widening on curves as per the manual, and shown on drawings | SP84 §2 | Auto `GEO-WIDEN-TABLE`, `GEO-EXTRA-WIDTH` | Yes |
| E8 | Gradient not steeper than ruling and limiting gradients | SP84 §2 | Auto `GEO-GRADE-RUL`, `GEO-GRADE-LIM` | Yes |
| E9 | Crest and sag vertical curve K values meet stopping and headlight sight distance | SP84 §2; SP23 | Auto `GEO-K-CREST`, `GEO-K-SAG` | Yes |
| E10 | Vertical curve minimum length | SP23 | Switched off `GEO-VC-MINLEN` (limits to confirm) | Yes, once limits are confirmed |
| E11 | Sight distance verified along the alignment; signs and markings where it cannot be met | TOR 4.12.3 (5) | AI `AI-E11` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| E12 | Carriageway and paved shoulder widths per lane configuration | SP84 §1, §2 | Auto `TCS-CW`, `TCS-PS` | Yes |
| E13 | Cross-section widths in the Main Report match the TCS drawings | consistency | Manual `DS-WIDTHS` | Yes, where the Main Report states them |
| E14 | Median, earthen shoulder, ROW, service road and footpath widths as per SP:84 | SP84 §1, §2 | AI `AI-E14` (width limits need IRC:SP:84 tables, not in references/) | Yes (TCS drawings) |
| E15 | Refuge lane of 50 m every 2 km (where the TOR asks) | TOR 4.12.3 (4)(iii) | AI `AI-E15` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| E16 | Sections with geometric deficiencies identified and improved | TOR 4.12.3 (2) | AI `AI-E16` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| E17 | Deviations from design standards listed with reasons (Schedule D / Design Report) | TOR 10.7 (3)(ii) | AI `AI-E17` (reason for each deviation); Auto: geometry findings become Advisory with the Schedule D deviation cited | Yes |
| E18 | Hill roads: hairpin bends and steep grades avoided; cross-sections every 25 m | TOR hill supplement 4.12.1, 4.12.3 | AI `AI-E18` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |

## F. Junctions, access and service roads

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| F1 | Type and design of every intersection identified | TOR 4.1 (xiii); TOR 4.12.3 (4)(iv), (9) | Auto `STR-JUNCTIONS`, `JN-TYPE` (a type for every listed junction); AI `AI-F1` (improvement design) | Partly |
| F2 | Junction list in Schedule B equals the Main Report's lists (chainage and type) | consistency | Auto `STR-JUNCTIONS`, `MR-JUNCTIONS-SCHB` | Yes |
| F3 | Summary junction counts equal the lists | consistency | Auto `MR-JUNCTION-COUNT` | Yes |
| F4 | Closely spaced cross roads examined: grade separation, service roads, closing some accesses | TOR 4.12.3 (7) | AI `AI-F4` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| F5 | Junction counts and costs in the cost estimate and PATSC match the junction lists (NH-753B PATSC slide 33 says 49 minor; Schedule B lists 26) | PATSC slides 16, 33 | Auto `SUM-FEATURES`, `MR-JUNCTION-COUNT`, `SUM-FEATURES-WORKBOOK` (counts), `COST-MR-WORKBOOK`, `COST-PATSC-WORKBOOK` (junction cost line), `COST-FOREIGN-CHAINAGE` (rows of the workbook's junction list outside the project) | Yes |
| F6 | Service roads in built-up areas and where local traffic needs segregation; effect on viability stated | TOR 4.4, 4.12.3 (10) | AI `AI-F6` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| F7 | Median openings located as per standards and shown on the linear chart | TOR 10.7 (3)(ix) | AI `AI-F7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| F8 | Grade-separated pedestrian or animal crossings where cross traffic is large | TOR 4.12.3 (8) | AI `AI-F8` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| F9 | Local people consulted on underpass and realignment needs | WM (t) | AI `AI-F9`; Auto `HAS-F9` (public consultation stated) | Needs doc |

## G. Pavement investigation and design

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| G1 | Test pits every 500 m and in each homogeneous section; composition and subgrade recorded per pit | TOR 4.11.3.2 (1), (4) | AI `AI-G1`; Auto `HAS-G1` (test pits stated) | Needs doc |
| G2 | Pavement condition survey: defects referenced and quantified; shoulders and embankment condition | TOR 4.11.3.2 (2); S2-7.6 | AI `AI-G2`; Auto `HAS-G2` (pavement condition survey stated) | Needs doc |
| G3 | Roughness survey: two runs per direction on wheel paths, in BI and IRI, homogeneous sections by cumulative difference | TOR 4.11.3.2 (3); IRC:SP:16 | AI `AI-G3`; Auto `HAS-G3` (roughness survey stated) | Needs doc |
| G4 | Structural strength (deflection) every 500 m, as per IRC:81 or FWD | TOR 4.11.3.2 (4); S2-7.10 | AI `AI-G4`; Auto `HAS-G4` (deflection survey stated) | Needs doc |
| G5 | Homogeneous sections by condition, strength and subgrade | TOR 4.11.3.3 (1) | AI `AI-G5`; Auto `HAS-G5` (homogeneous sections stated) | Needs doc |
| G6 | Subgrade soil: at least 3 samples per homogeneous segment or 3 per soil type, whichever is more; on new alignments a test pit every 5 km or per soil type; in-situ density, moisture and DCP CBR at each pit | TOR 4.11.3.3 (2), (3) | AI `AI-G6` | Needs doc |
| G7 | Design CBR is the 90th percentile of the test results (NH) | IRC37 cl. 6.2.2 | Auto `PAV-CBR-P90` | Yes |
| G8 | Subgrade CBR used matches the borrow-soil test results | IRC37 | AI `AI-G8` (borrow source, effective CBR method); Auto `PAV-CBR-BASIS` (design CBR vs tests); Manual `PAV-CBR` | Yes (Annexure tables) |
| G9 | Design period at least 20 years for flexible pavement on NH | IRC37 cl. 4.3.1 | Auto `PAV-PERIOD` | Yes |
| G10 | Lane distribution factor as per IRC:37 for the lane configuration | IRC37 cl. 4.5.1.5 | Auto `PAV-LDF` | Yes |
| G11 | VDF from the axle load survey | IRC37 cl. 4.5; TOR 4.9.5 | Auto `PAV-VDF-USED`, `TRF-VDF-USED` (one-to-one classes); AI `AI-G11` (combined classes worked out from the survey) | Yes (with C5) |
| G12 | MSA per year = traffic × VDF × LDF × D × 365; totals and cumulative add up | IRC37 eq. 4.5 | Auto `TRF-MSA-YEAR`, `TRF-MSA-TOTAL`, `TRF-MSA-CUM` | Yes |
| G13 | Adopted design traffic not below the cumulative MSA for the design period | IRC37 cl. 4.6.1 | Auto `PAV-MSA` | Yes |
| G14 | Layer thicknesses and materials meet IRC:37 for the design MSA and CBR (bitumen grade, DBM for ≥ 20 msa) | IRC37 cl. 9 | Auto `PAV-SURFACE-BINDER` `PAV-DBM-VG40` `PAV-GSB-MIN` `PAV-RELIABILITY` (binder and GSB minimums; not the full design catalogue) | Yes (design catalogue checks) |
| G15 | Main Report pavement values equal the Pavement Design Report | consistency | Auto `DS-PAV-MATCH` | Yes |
| G16 | TCS drawing layer labels equal the designed thicknesses | consistency | Auto `PAV-LAYERS` | Yes |
| G17 | BOQ measured depths equal the designed thicknesses | consistency | Auto `PAV-LAYERS-BOQ` | Yes |
| G18 | Both rigid and flexible options studied; choice on life-cycle cost | TOR 4.12.4 (3) | AI `AI-G18` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| G19 | Design inputs justified; methodology with flowchart; assumptions stated | TOR 4.12.4 (4) | AI `AI-G19` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| G20 | Overlay for existing pavement per homogeneous section, with regulating and crack-inhibiting layer | TOR 4.12.4 (5) | AI `AI-G20`; Auto `HAS-G20` (overlay design stated) | Needs doc |
| G21 | Paved shoulders designed as part of the main carriageway pavement | TOR 4.12.4 (7) | AI `AI-G21` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Yes (TCS layers) |
| G22 | Recycling and geosynthetics considered; alternative low-GHG materials compared (MoRTH circular 20.11.2013) | TOR 4.11.5 (1), 4.12.4 (6) | AI `AI-G22` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| G23 | Maintenance and strengthening schedule over the life | TOR 4.12.4 (8) | AI `AI-G23` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| G24 | Rigid pavement designed as per IRC:58 | IRC:58 | AI `AI-G24` (IRC:58 design shown); Auto `PAV-RIGID-INPUTS` (inputs stated); thickness not recomputed: IRC:58 not in references/ | Yes (not yet coded) |
| G25 | Pavement design takes material characteristics and the traffic forecast into account | WM (n) | AI `AI-G25`; Auto via G7–G17 | Partly |

## H. Materials, geotechnical and embankments

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| H1 | Borrow areas and quarries surveyed extensively; multiple borrow areas; distance, quantity, cost and transport shown | WM (f); TOR 4.11.5; S2-10.2; S4-11.3 | AI `AI-H1`; Auto `HAS-H1` (borrow areas or quarries stated) | Needs doc (Materials Report) |
| H2 | Mass haul diagram and quarry charts | TOR 4.11.5 (1) | AI `AI-H2`; Auto `HAS-H2` (mass haul diagram stated) | Needs doc |
| H3 | Lab tests on materials and soils per IS:2720 and MoRTH; bituminous and concrete mix designs | TOR 4.11.5 (5); SP19 App. 10 | AI `AI-H3`; Auto `HAS-H3` (laboratory tests per is:2720 or mix designs stated) | Needs doc |
| H4 | Water for construction tested per IS:456 | S2-10.4; S4-11.15 | AI `AI-H4`; Auto `HAS-H4` (water tested per is:456 stated) | Needs doc |
| H5 | No material taken from the ROW except levelling and formation cuts | TOR 4.11.5 (2) | AI `AI-H5` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| H6 | Fly ash used within 100 km of thermal power stations (mandatory) | TOR 4.12.5 (1) | AI `AI-H6` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| H7 | Embankments over 6 m high designed in detail; also on poor soils | TOR 4.1 (xii), 4.12.5 (2) | AI `AI-H7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly (heights from P&P) |
| H8 | Problem soils located with improvement measures (stabilisation) | TOR 10.7 (3)(iii) | AI `AI-H8` | Needs doc |
| H9 | Borehole layout for structures: 6–30 m one abutment (+ one intermediate if multi-span); 30–60 m one abutment + one intermediate; over 60 m every abutment and pier | TOR 4.11.4.4 table | AI `AI-H9`; Auto `HAS-H9` (boreholes stated) | Needs doc (borehole logs) |
| H10 | Approach road boreholes at each major change or every 2 km, 2 m below embankment base | TOR 4.11.4.4 (7) | AI `AI-H10`; Auto `HAS-H10` (boreholes stated) | Needs doc |
| H11 | Soil investigation per IRC:78 by a MoRTH-empanelled geotechnical consultant; foundation type and depth recommended | TOR 4.11.4.4 (4), (6); S4-4.11 to 4.14 | AI `AI-H11`; Auto `HAS-H11` (soil investigation per irc:78 stated) | Needs doc |
| H12 | Sub-soil and subgrade investigations accurate, reliable and detailed enough | WM (j) | AI `AI-H12` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| H13 | Environmental restrictions on quarries considered; rehabilitation of borrow areas proposed | TOR 4.11.5 (3), (4) | AI `AI-H13` | Needs doc |

## J. Hydrology and drainage

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| J1 | Hydrological and hydraulic study per IRC:SP:13 and IRC:5 | TOR 4.11.4.2; S2-9.1 | AI `AI-J1`; Auto `HAS-J1` (hydrological and hydraulic study stated) | Needs doc (Design Report Part II) |
| J2 | HFL, LWL, LBL, scour level, design discharge, linear waterway, foundation depth, SBC, clearances, free board, seismic and wind data determined | TOR 4.12.6 (1) | AI `AI-J2` | Needs doc |
| J3 | High flood level, water table and ponded water level stated | S2-9.2 to 9.4; S4-4.16 to 4.18 | AI `AI-J3` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| J4 | Bridge clearance and road level above HFL with free board | IRC:5; SP84 | AI `AI-J4` (levels, freeboard, clearance per bridge); Auto `STR-HFL-SCHB`, `STR-HFL-PP` (HFL stated); freeboard limit not checked: IRC:5 not in references/ | Yes, once HFL is read |
| J5 | Hydraulic parameters based on correct data and field survey | WM (j) | AI `AI-J5` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| J6 | Roadside drainage designed for the whole length and tied into cross drainage; outfalls shown | TOR 4.1 (xiv), 4.12.7 (1), (3) | AI `AI-J6` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| J7 | Special drainage at superelevated sections, high embankments, cuts and urban sections | TOR 4.12.7 (2) | AI `AI-J7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| J8 | One drainage drawing sheet per 5 km | TOR 4.12.1 (xi), 4.12.7 (3) | AI `AI-J8` | Yes |
| J9 | Drain lengths in the BOQ match the drainage layout | consistency; PATSC slide 34 | AI `AI-J9` (drain lengths by code wait for a later batch) | Yes |
| J10 | Sub-surface drainage, blanket courses, sub-drains; catch-water drains | SP19 App. 9 1.4 | AI `AI-J10` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| J11 | River cross-sections at 500 m spacing; annual peak flood series for at least 15 years | TOR hydrology (p. 96) | AI `AI-J11` | Needs doc |
| J12 | Model study needed or not stated | TOR 4.12.6 (1)(xvii) | AI `AI-J12` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |

## K. Bridges and structures

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| K1 | Inventory and condition survey of all existing bridges, culverts and structures | TOR 4.11.4.1, 4.11.4.3; S2-7.15, 7.16 | AI `AI-K1`; Auto `HAS-K1` (condition survey of existing structures stated) | Needs doc |
| K2 | Existing structures: retain, widen, repair (IRC:SP:40, SP:35) or reconstruct, with reasons; dismantling avoided where possible | TOR 4.12.6 (6)–(8) | AI `AI-K2` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| K3 | GAD and alignment plan with alternatives and costs, approved by NHAI before detailed design | WM (p); TOR 4.12.6 (2) | AI `AI-K3` | Needs doc |
| K4 | ROB/RUB drawings approved by Railways; spans of standard length or justified | WM (o); TOR 4.12.6 (3), (5); ST-7.6 | AI `AI-K4` | Outside DPR |
| K5 | GADs across canals approved by the irrigation authority | TOR 4.12.6 (4) | AI `AI-K5` | Outside DPR |
| K6 | VUP, LVUP, SVUP vertical and horizontal clearances not below SP:84 minimums | SP84 | Auto `STR-VUP-VC/HC`, `STR-LVUP-VC/HC`, `STR-SVUP-VC/HC`, `STR-PUP-VC` | Yes |
| K7 | Pipe culvert diameter not below the minimum; existing pipes below 900 mm replaced | SP84 | Auto `STR-PIPE-NEW`, `STR-PIPE-OLD` | Yes |
| K8 | Every Schedule B structure appears on the P&P drawings | consistency | Auto `XD-SCHB-DRAW` | Yes |
| K9 | Span arrangement equal in Schedule B and drawings | consistency | Auto `XD-SPAN` | Yes |
| K10 | Structure counts by type equal across Schedule B, Main Report, PATSC and cost estimate | consistency; PATSC slides 15, 16 | Auto `SUM-FEATURES`, `SUM-FEATURES-MR`, `SUM-FEATURES-SCHB`, `SUM-FEATURES-PP`, `SUM-FEATURES-CE` (Main Report, PATSC, Schedule B, drawings, and each structure list sheet of the cost estimate inside the project limits) | Yes |
| K11 | Retaining walls where land is not enough for slopes; RE wall on techno-economic grounds | TOR 4.12.6 (11) | AI `AI-K11` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| K12 | Protection and river training works designed where needed | TOR 4.12.1 (xv), 4.12.6 (10) | AI `AI-K12` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| K13 | Structures with inadequate width widened or reconstructed as per MoRTH | TOR 4.12.6 (7) | AI `AI-K13` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| K14 | Skew angles stated; traffic diversion routes for construction | ST-6.6, 6.7 | AI `AI-K14` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| K15 | Design calculations with computer output included | TOR 10.7 (3)(ii) | AI `AI-K15`; Auto `HAS-K15` (design calculations stated) | Needs doc |

## L. Road safety, signs, markings, lighting

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| L1 | Road safety requirements taken care of; road safety audit at design stage | WM (s); TOR (RSA checklists, p. 97–101) | AI `AI-L1` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| L2 | Signs as per IRC:67 | TOR 4.12.8 | Partly auto `SIGN-DRAWN-PRICED` (signs read from the drawings by shape and colour and counted against the sign schedule; type, size and placement stay with Manual `RF-SIGNS`) | Partly (drawn as symbols) |
| L3 | Markings as per IRC:35 | TOR 4.12.8 | Manual `RF-MARKINGS` | Partly |
| L4 | Crash barriers where needed (high fills, bridges, medians) | TOR 4.12.8 | Manual `RF-BARRIERS` | Partly |
| L5 | Locations of signals, signs, markings, overhead signs, barriers, delineators given in the reports and drawings | TOR 4.12.8 | AI `AI-L5` (with GEMINI_API_KEY; orange at best, quotes verified on the page); Auto `SIGN-DRAWN-PRICED` (signs located on the drawings by computer vision) | Partly |
| L6 | Curve data on the road furniture drawings equal the curve report | consistency | Auto `XD-CURVE-RF` | Yes |
| L7 | Highway lighting at junctions, built-up sections and structures | TOR 10.7 (ix) | AI `AI-L7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| L8 | Traffic management and safety plan during construction | TOR 4.12.13 (3) | AI `AI-L8`; Auto `HAS-L8` (traffic management plan during construction stated) | Needs doc |
| L9 | Fencing and physical barriers where needed | TOR 4.4 | AI `AI-L9` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |

## M. Wayside facilities

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| M1 | Toll plaza location from traffic studies and land; designed as per code; agreed with NHAI | TOR 4.3, 4.12.10 | Manual `FAC-TOLL` | Partly |
| M2 | Toll plaza spacing from the neighbouring plaza (NH fee rules: 60 km; NH-753B is 50.24 km and explained) | PATSC slide 24 | Auto `TOLL-SPACING` (60 km, orange: officer judges the reason), `TOLL-GAP-STATED` | Yes (with the neighbour's chainage) |
| M3 | Toll plaza in Schedule C equals drawings and cost | consistency | Manual `FAC-TOLL` | Yes |
| M4 | Bus bays and shelters at built-up locations; location reviewed | TOR 4.12.13, 4.13.1 (5)(b) | Manual `FAC-BUS-BAY` | Yes |
| M5 | Bus shelters in Schedule C appear on the furniture drawings, same side | consistency | Auto `RF-BUS-SHELTER` | Yes |
| M6 | Truck lay-byes in Schedule C appear on the drawings | consistency | Auto `FAC-TRUCK-LAYBY` | Yes |
| M7 | Rest areas, parking, weighing stations about every 50 km; type of weighing system justified | TOR 4.12.11 | AI `AI-M7` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| M8 | Facility counts equal across Schedule C, Main Report, PATSC and BOQ | consistency | Auto `SUM-FEATURES`, `SUM-FEATURES-SCHC`, `SUM-FEATURES-RF`, `SUM-FACILITIES-CE` (facilities priced by number in the BOQ sheets the recap uses); Manual `FAC-FURNITURE-QTY` | Yes |
| M9 | Plantation stretch lengths equal their chainages | arithmetic | Auto `FAC-PLANTATION` | Yes |
| M10 | Arboriculture and landscaping plan; trees retained or transplanted where possible | TOR 4.12.9 | AI `AI-M10` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| M11 | Petrol pumps per OISD guidelines | TOR 4.12.11 | AI `AI-M11` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |

## N. Environment and social

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| N1 | Environmental screening and social data collected diligently | WM (g); S2-11, 12 | AI `AI-N1` | Needs doc (EIA) |
| N2 | EIA: baseline, impacts, mitigation, alternatives (with and without project) | TOR 4.13.1 (1)–(4); S4-12.1 to 12.6 | AI `AI-N2`; Auto `HAS-N2` (environmental impact assessment stated) | Needs doc |
| N3 | Land, air, water, noise and biological environment: data, impact, mitigation | S4-12.2 to 12.6 | AI `AI-N3` | Needs doc |
| N4 | Environmental management and monitoring plan for air, water, noise; costs in the project cost | TOR 4.13.1 (7), (8); S4-12.8 | AI `AI-N4`; Auto `HAS-N4` (environmental management plan stated) | Needs doc |
| N5 | Enhancement of cultural property, junctions, water bodies, borrow areas | TOR 4.13.1 (5) | AI `AI-N5` | Needs doc |
| N6 | Public consultation with dates and outcomes | S2-12.2 to 12.4; S4-7.2, 12.7 | AI `AI-N6`; Auto `HAS-N6` (public consultation stated) | Needs doc |
| N7 | RAP based on a 25 % socio-economic survey and a 100 % census of affected people | TOR 4.13.2.3 | AI `AI-N7`; Auto `HAS-N7` (resettlement action plan stated) | Needs doc |
| N8 | Measures to minimise resettlement; implementation budget | S4-12.11, 12.13 | AI `AI-N8` | Needs doc |
| N9 | Eco-sensitive zone, wildlife sanctuary and forest lengths stated consistently | PATSC slides 13, 39 | Auto `ENV-LEN-MATCH` (eco-sensitive zone, sanctuary and forest lengths, Main Report vs PATSC, same basis only) | Yes |
| N10 | Environmental mitigation cost in the project cost | PATSC slide 27 | Auto `COST-HAS-ENV`, `COST-SUBEST-MATCH` | Yes |

## P. Land acquisition

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| P1 | Schedule of landholdings from revenue records, with costs from district authorities | TOR 10.5 (1); S3-10.1 | AI `AI-P1`; Auto `HAS-P1` (schedule of landholdings from revenue records stated) | Needs doc |
| P2 | Total land, land available, land to acquire (forest, private, government) stated and adding up | S3-10.5; PATSC slide 12 | Auto `LAND-MR-PATSC`, `LAND-MR`, `LAND-WORKBOOK-MR`, `PDF-TOTAL`, `LAND-SUM` (figures consistent; each land table adds up to its total) | Yes (arithmetic on the PATSC/Main Report table) |
| P3 | LA plan on digital cadastral map | S3-10.6 | AI `AI-P3`; Auto `HAS-P3` (cadastral map stated) | Needs doc |
| P4 | 3a, 3A, 3D, 3G notification status and dates | TOR (p. 41); S3-10.7 to 10.12; S6-10 | AI `AI-P4` (status and dates); Auto `PROJ-LA-STATUS` (status or date in the PATSC land table) | Partly |
| P5 | LA report in Hindi and English | TOR 10.5 (1) | AI `AI-P5` | Needs doc |
| P6 | Compensatory afforestation plan, land and cost | TOR 10.5 (2) | AI `AI-P6` (the plan); Auto `HAS-P6` (a compensatory afforestation plan or land stated), `COST-HAS-ENV`, `LAND-WORKBOOK-MR` (cost line and forest areas) | Needs doc |
| P7 | Kilometre-wise trees to be felled, by type and girth, valued at District Forest Office rates | TOR 10.4 (3)(iv); S3-3.3 | AI `AI-P7`; Auto `HAS-P7` (trees to be felled stated) | Needs doc |
| P8 | LA cost in the project cost | PATSC slide 27 | Auto `COST-HAS-LA`, `COST-SUBEST-MATCH` | Yes |

## Q. Utilities

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| Q1 | Overground and underground utilities identified (underground by GPR or equivalent) | TOR 4.11.2.2 (2); S3-5.1, 5.2 | AI `AI-Q1` | Needs doc |
| Q2 | Relocation plan made with the owning authorities, showing ROW and topography | WM (l); S3-5.4 | AI `AI-Q2`; Auto `HAS-Q2` (utility relocation plan stated) | Needs doc |
| Q3 | Shifting estimates from the authorities, at current SoR, approved | S3-5.5; S6-5.2, 5.3; TOR 10.10 (2) | AI `AI-Q3` | Needs doc |
| Q4 | Utility shifting cost in the project cost | PATSC slide 26 | Auto `COST-HAS-UTILITY`, `COST-SUBEST-MATCH` | Yes |

## R. Clearances

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| R1 | Need for environmental clearance assessed (EIA notification 2006: highways over 100 km with extra land) | S3-2.1; PATSC slide 13 | AI `AI-R1` (EC need with length and extra land); Auto `CLR-EC` (length over 100 km); EIA Notification limits not in references/ | Partly |
| R2 | Forest clearance: area of forest land, Stage I and final approvals | S3-3; S6-3; PATSC slide 14 | AI `AI-R2` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| R3 | Wildlife and eco-sensitive zone clearance need assessed | S3-4; S6-4; PATSC slide 13 | AI `AI-R3` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| R4 | Railway clearance for ROB/RUB; GAD approval | S3-8; S6-8 | AI `AI-R4` | Outside DPR |
| R5 | Other clearances (irrigation, CRZ, archaeology) identified | S3-9; SP19 App. 11 B | AI `AI-R5` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| R6 | Status of every clearance stated consistently across documents | PATSC slides 13, 14 | Auto `CLR-MR-PATSC` (Main Report vs PATSC) | Yes |

## S. Cost estimate, rates and BOQ

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| S1 | Cost estimates realistic: market, State PWD and similar project rates | WM (h) | Manual `COST-RATES` | Partly (needs the SoR) |
| S2 | Rate analysis for every item, as per the latest SoR; material rates at source, carriage, labour, machinery shown | TOR 10.7 (3)(vi); S2-18.1; S4-14.1 | Manual `COST-RATES` | Needs doc (Rate Analysis volume) |
| S3 | BOQ items consistent with drawings and specifications; unambiguous | WM (q), (u) | Auto `XD-TCS-*`, `PAV-LAYERS-BOQ`, `BOQ-SPEC-REF` (a specification clause on every BOQ line), `SIGN-DRAWN-PRICED` (signs drawn vs signs priced); AI `AI-S3` | Partly |
| S4 | BOQ gives quantities of cement, steel and bitumen for the price adjustment formula | WM (r) | Auto `BOQ-MATERIALS` (material work-item quantities in the workbook); AI `AI-S4` (total quantities for price adjustment) | Yes |
| S5 | Quantity × rate = amount | arithmetic | Auto `BOQ-ARITH` | Yes |
| S6 | BOQ quantities equal their measurement sheets; not typed in; not taken from another item | arithmetic | Auto `BOQ-QTY-MISMATCH`, `BOQ-QTY-TYPED`, `BOQ-QTY-WRONG-ITEM` | Yes |
| S7 | Measurement totals equal the sum of their lines | arithmetic | Auto `BOQ-MES-SUM` | Yes |
| S8 | No spreadsheet error values | data | Auto `BOQ-INVALID` | Yes |
| S9 | Sub-estimates add up to total civil cost | arithmetic | Auto `BOQ-RECAP` | Yes |
| S10 | TCS sheet of the estimate covers every TCS segment with the same type | consistency | Auto `XD-TCS-COVER`, `XD-TCS-CODE` | Yes |
| S11 | Centages (contingency, escalation, supervision, O&M, IDC, GST, labour cess) at the rates in force, computed on the right base | PATSC slide 26 | Auto `COST-ABSTRACT`, `COST-RATE-MATCH`, `COST-NORMATIVE-RANGE` (arithmetic, rates and bases across documents); AI `AI-S11` (basis of each rate); `COST-LABOUR-CESS` switched off: limits to confirm | Yes |
| S12 | Civil cost compared with MoRTH normative cost; differences explained | PATSC slides 28–35 | AI `AI-S12` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly (needs the normative cost figures) |
| S13 | Cost abstract in the PATSC deck and Main Report equals the cost estimate workbook | consistency | Auto `COST-MR-PATSC`, `COST-MR-WORKBOOK`, `COST-PATSC-WORKBOOK` | Yes |
| S14 | Value engineering and costing done | TOR 4.1 (xv) | AI `AI-S14` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| S15 | Escalation stated | S2-13.2 | Auto `COST-ESCALATION`, `COST-ESCALATION-ONE` | Yes |
| S16 | Printed totals equal the sum of their columns (all PDFs) | arithmetic | Auto `PDF-TOTAL` | Yes |

## T. Economic and financial analysis

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| T1 | Parameters match the implementation mode (EPC, HAM, BOT) | WM (i) | AI `AI-T1` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| T2 | Cost, revenue, assumptions stated; EIRR, FIRR, sensitivity, viability | S2-14; S4-8; IRC:SP:30 | AI `AI-T2`; Auto `HAS-T2` (eirr or firr stated) | Needs doc |
| T3 | Project cost used in the analysis equals the cost estimate | consistency | Auto `ECON-COST` (an explicit analysis capital cost against the workbook); AI `AI-T3` | Yes, once the analysis is given |
| T4 | Contract packaging and implementation schedule | TOR 4.1 (xvii) | AI `AI-T4` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |
| T5 | Construction programme (working season, low-water periods) | SP19 App. 9 1.7 | AI `AI-T5` (with GEMINI_API_KEY; orange at best, quotes verified on the page) | Partly |

## U. Technical schedules (concession agreement)

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| U1 | Schedule A (site), B (development), C (facilities), D (specifications and standards) present | S5-1 to 4 | Auto `COMP-DOCS` | Yes |
| U2 | Section lengths in the schedules equal their chainages | arithmetic | Auto `SEC-LENGTH` | Yes |
| U3 | Schedule B structures and junctions match the drawings and Main Report | consistency | Auto `XD-SCHB-DRAW`, `XD-SPAN`, `STR-JUNCTIONS` | Yes |
| U4 | Schedule C facilities match drawings and BOQ | consistency | Auto `FAC-TRUCK-LAYBY`, `RF-BUS-SHELTER`; Manual `FAC-*` | Yes |
| U5 | Schedule D lists every deviation from the manual | consistency | AI `AI-U5`; Auto: rules keep full severity where Schedule D lists no matching deviation (width and sight-distance limits need IRC:SP:84 text) | Yes |

## V. Drawings

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| V1 | Drawings can be built without further instructions ("good for construction") | WM (m); TOR 10.7 (3)(ix) | AI `AI-V1` (drawing text only; with GEMINI_API_KEY; orange at best, quotes verified on the page) | Judgement |
| V2 | P&P at 1:2500 H, 1:250 V, one km per sheet, A2 | TOR 10.7 (3)(ix) | Auto `PP-PLAN-SCALE`, `PP-SCALE`, `PP-SCALE-V`, `PP-PAPER`, `PP-KM-PER-SHEET` (scales, PDF size, one km per sheet) | Yes |
| V3 | Drawing set has: alignment and profile, cross-sections every 50 m, TCS with pavement, every culvert and bridge, junctions, signs and markings, toll plaza, bus bays, rest areas | TOR 10.7 (3)(ix); SP19 App. 9 3 | AI `AI-V3` (cross-sections, every structure); Auto `DRAW-SET` (drawing titles) | Yes |
| V4 | Linear chart: widening scheme, median openings, junctions, structures, service roads, signs, toll plaza, bus bays | TOR 10.7 (3)(ix) | AI `AI-V4` (contents); Auto `DRAW-PLANS` (a linear chart in the package) | Partly |
| V5 | TCS drawings show future widening; urban sections show footpaths, drainage, lighting | TOR 10.7 (3)(ix) | Auto `TCS-FUTURE`, `TCS-URBAN` (future widening; footpath, drain and street lighting labelled) | Partly |
| V6 | LA plans and material source drawings | SP19 App. 9 3 (ii), (iii) | AI `AI-V6`; Auto `HAS-V6` (land acquisition plans stated) | Needs doc |
| V7 | Drawings, BOQ and specifications compatible | WM (u) | Auto `XD-*`, `PAV-LAYERS-BOQ`, `BOQ-SPEC-REF`, `SIGN-DRAWN-PRICED`; AI `AI-S3` | Partly |
| V8 | Curve data on drawings equal the curve report | consistency | Auto `XD-CURVE` | Yes |

## W. Technical specifications

| # | Check | Source | Tool now | Can the tool do it? |
|---|---|---|---|---|
| W1 | MoRTH Specifications for Road and Bridge Works followed; special specifications only for items not covered, with quality norms | TOR 10.7 (3)(v); S2-17 | AI `AI-W1`; Auto `HAS-W1` (morth specifications for road and bridge works stated) | Needs doc |

---

## Count

| Section | Checks | Auto now | AI (needs key) | Manual in tool | Not in tool, or only partly |
|---|---|---|---|---|---|
| A Completeness and process | 19 | 5 | 14 | 0 | 0 |
| B Project description and existing road | 16 | 3 | 13 | 0 | 0 |
| C Traffic surveys and forecast | 17 | 7 | 9 | 1 | 0 |
| D Topographic survey and alignment | 13 | 2 | 11 | 0 | 0 |
| E Geometric design (IRC:SP:84 for four-laning) | 18 | 9 | 7 | 2 | 0 |
| F Junctions, access and service roads | 9 | 4 | 5 | 0 | 0 |
| G Pavement investigation and design | 25 | 10 | 15 | 0 | 0 |
| H Materials, geotechnical and embankments | 13 | 0 | 13 | 0 | 0 |
| J Hydrology and drainage | 12 | 0 | 12 | 0 | 0 |
| K Bridges and structures | 15 | 5 | 10 | 0 | 0 |
| L Road safety, signs, markings, lighting | 9 | 1 | 5 | 2 | 1 |
| M Wayside facilities | 11 | 5 | 3 | 3 | 0 |
| N Environment and social | 10 | 2 | 8 | 0 | 0 |
| P Land acquisition | 8 | 2 | 6 | 0 | 0 |
| Q Utilities | 4 | 1 | 3 | 0 | 0 |
| R Clearances | 6 | 1 | 5 | 0 | 0 |
| S Cost estimate, rates and BOQ | 16 | 12 | 2 | 2 | 0 |
| T Economic and financial analysis | 5 | 1 | 4 | 0 | 0 |
| U Technical schedules (concession agreement) | 5 | 4 | 1 | 0 | 0 |
| V Drawings | 8 | 4 | 4 | 0 | 0 |
| W Technical specifications | 1 | 0 | 1 | 0 | 0 |
| **Total** | **240** | **78** | **151** | **10** | **1** |

Counted by `tools/checklist_counts.py` from the rows above (Manual includes switched-off checks), using the "Tool now" column: a row counts as Auto only when that column starts with Auto, and as AI when it starts with "AI" (answered by the AI with quotes the code verifies; always orange, never a plain pass).
