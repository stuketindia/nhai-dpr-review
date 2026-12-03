---
title: "DPR Review: pitch script"
subtitle: "10 minutes: slides, live demo moments, and answers for the Q&A"
---

# The three lines to land

1. **"No finding without proof."** Every finding comes with its page or cell, the value, the clause and the action.
2. **"A chatbot answers. DPR Review audits."** We check everything, not only what someone thinks to ask.
3. **"A ₹32 crore question, found in 6 minutes."** Say it at the start and again at the end.

Speak slowly on numbers. Pause after each one.

# Slide by slide

**1. Title (15 s).** "We built DPR Review. One promise: no finding without proof."

**2. ₹32 crore (40 s).**
- "On the sample DPR, the utility shifting sheet adds up to ₹10 crore. The project cost carries ₹42.37 crore. That is a ₹32 crore question, inside a 74-sheet workbook."
- "Our tool flagged it in the first 6 minutes, with both cells."
- *Pause.* "That is one of 324."

**3. The problem (30 s).** "A DPR is 650 pages, and today it is reviewed by sampling. What is not sampled is not checked. Errors surface at execution, where they cost the most."

**4. Chatbot vs auditor (45 s).**
- "Most AI tools answer questions. A chatbot only checks what you think to ask, and it sounds confident even when it is wrong."
- "DPR Review runs 357 checks on every page, every time. When it cannot check something, it says so, in red, with the reason."
- "Your own problem statement asks for this: reliability, *rather than* a general-purpose chatbot."

**5. Every page read (30 s).** Point at the screenshot. "Each dot on this road is a finding at its chainage. Green, orange, red: how sure the tool is, always visible."

**6. How it works (40 s).**
- "Read, verify, store, link, check, judge, review, report."
- "The step that matters is **verify**. Every value is re-opened at its page or cell before it is used. If it cannot be found again, it is never used."

**7. Built to the brief (20 s).** "Every expected characteristic in the notice, line by line: evidence, severity, nothing unsupported, officer decides."

**8. NH-753B in 6 minutes (30 s).** "650 pages. 28,179 values. 98 % re-found at source; the rest flagged for a person, never used silently. 357 checks. 324 findings."

**9–11. The findings (live demo, 3 min).** Switch to the dashboard; see *Live demo* below.

**12. Officer in control (30 s).** "A circular changes a limit? The officer edits the rule, gives a reason, and previews the effect before it goes live. No code, full history."

**13. Ask the DPR (30 s).** "Yes, we have a chat too. It is the last layer, not the product: the 357 checks and 324 findings exist without it. Unlike a general chatbot, it must cite a page or cell for every sentence, or stay silent. Tag a question to a document, a check or a finding, or ask about the whole package."

**14. Accuracy (40 s).**
- "Two kinds of accuracy. Extraction: 98.2 % of values re-found at their source, measured on every value."
- "Findings: we checked 36 of the strongest by hand against the documents. All 36 held."
- "And we show the false positives we found and fixed while building. We would rather show you our mistakes than hide them."

**15. What it gives back (30 s).**
- "Illustration, with our assumptions on the slide: 100 DPRs a year, 3 officer-days each for a first pass."
- "That is 300 officer-days of searching. DPR Review does it in about 10 hours of machine time, and officers spend their days on the findings."
- "Replace our assumptions with NHAI's figures; the shape stays the same."

**16. Innovation, feasibility, scale (40 s).** Name each card and its marks:
- **Innovation:** evidence-first, AI bounded by code.
- **Feasibility:** working today, on a laptop, offline.
- **Scale:** rules and document names change without code; many DPRs in parallel; an on-premises model can replace the cloud.

**17. Roadmap (30 s).** "Live today: all 240 checklist items handled, and computer vision reading the signs on the drawings. Phase 2: the AI layer on an on-premises model, and an expert audit with your engineers. Phase 3: computer vision for GAD geometry and sign pictograms, and tracking observations across R0, R1, R2."

**18. Close (15 s).** "A ₹32 crore question in 6 minutes. No finding without proof. The officer decides. Thank you."

# Live demo (3 minutes)

1. **Geometry: Findings, filter GEO-R-ABS, open Ch. 138+600.**
   - "230 metre radius. Here is the curve report cell, here is the drawing, here is the clause: IRC:SP:84 says 250 minimum."
   - Click **Accept**.
2. **Schedule against drawing: filter XD-SCHB-DRAW, Ch. 147+960.**
   - "Schedule B says major bridge; the drawing shows it under another type. Both pages, side by side."
3. **The wow moment: filter COST-FOREIGN-CHAINAGE.**
   - "This cost workbook carries 7 sheets from another project: chainages km 1 to 75, on a road from km 116 to 172."
   - Open the railway sheet. "A rail overbridge at 25+941, on a road with no railway crossing."
   - *Pause.* "No sampling review finds this."
4. **Computer vision: filter SIGN-DRAWN-PRICED, open the chevron finding.**
   - "No text on these drawings says 'chevron'. The tool looks at the drawing itself: it removes the satellite photo and finds every sign by its colour and shape, even turned along the road."
   - "770 chevron signs drawn on 58 sheets, each counted once. The sign schedule prices 550." Point at the highlighted workbook cell and the drawing beside it.
5. **Utility: filter COST-SUBEST-MATCH.** "₹10 crore against ₹42.37 crore." Click **Ask the assistant about this finding** and show the cited cells.
6. **Export:** download the observation letter. "Accepted findings, each with page, clause and action. Ready for the committee."

**If something fails live:** switch to the screenshots in the deck and keep talking. Never apologise at length.

# Questions judges are likely to ask, and the answers

**"Did the AI run on this sample?"**
- "The AI layer is built and tested with every quote verified on the page. It needs a model key, which we kept switched off for the sample, as the data may not leave."
- "With a key, or an on-premises model, it runs. All 324 findings you saw come from the code-based checks, which need no AI at all."

**"How accurate is it?"** "98.2 % of 28,179 values re-found at their source, measured automatically. 36 of 36 hand-checked findings confirmed. The next step is an expert audit with your engineers; the labelling sheet and the scoring command are already built."

**"Will it work on another DPR?"**
- "The parsers are not tied to NH-753B. No place name, highway number or chainage of the sample is in the code; a test checks it on every build."
- "When a DPR names a sheet or column differently, the AI proposes the match and an officer approves it once."

**"What about drawings?"**
- "We read every label, legend and title block as text; that is how we matched Schedule B to the Plan & Profile."
- "And we read the drawing itself. Computer vision finds every chevron, warning triangle, hazard marker and red-ringed sign on the road furniture sheets, by colour and shape, with no AI key. A sign counts only if it is found twice, at two resolutions, and the verifier finds it again in the cited box. That is how we found 770 chevrons drawn against 550 priced."
- "Next: the pictogram inside each sign, and GAD geometry."

**"What if IRC codes or circulars change?"** "Limits are data, not code. The officer edits the rule, gives the reason, previews the effect. Every rule quotes its clause; where we could not confirm a limit from the code text, the rule ships switched off until it is confirmed."

**"Does data leave NHAI?"** "No. It runs on a laptop, offline. The optional AI can be an on-premises model."

**"You also have a chatbot; isn't that the same thing?"** "Our chat sits on top of the auditor and can only repeat what it can prove: every sentence cites a page, cell or finding, and anything it cannot back is removed before the officer sees it. A general chatbot has no such check."

**"Why not just use ChatGPT on the PDFs?"** "Because it answers what you ask and sounds sure when it is wrong. We check everything, prove every finding, and say 'not checked' when we cannot."

**"How long to deploy?"** "It runs today on a laptop. A pilot needs NHAI's next DPR package and an officer's time to review the findings."
