# AI checks: questions code cannot answer, answered only with quotes the code verifies

**Date:** 1 Dec 2026. **Asked by the user:** build the hybrid part (code + AI) for checklist items code alone cannot do. The Gemini key is supplied at the end. Until then everything runs against a fake model in tests, and the real outcome is red "AI checks not run: no GEMINI_API_KEY".

## What the AI is allowed to do

The AI is allowed one thing: read a few passages of the DPR that code picked, answer one fixed question about them, and **copy the exact words** that support its answer.

Code then does everything that decides trust:

1. **Picks the passages.** It ranks the stored text chunks of the named documents by the check's keywords, takes the best 8 (at most about 12,000 characters) and numbers them.
2. **Fixes the answer set:** `yes` | `partly` | `no` | `not_found`, plus a one or two sentence reason, plus quotes `{passage, quote}`.
3. **Verifies every quote.** It must appear in the cited passage's text (whitespace and case folded) **and** on the PDF page inside the box code computes. Quotes that fail are dropped and recorded as rejections.
4. **Downgrades unsupported claims.** If the answer is yes, partly or no but no quote survived, the answer becomes `unsupported`. The finding is "the AI's answer could not be backed by the document's words".
5. **Caps everything at orange.** Every AI result is orange: the method is `llm_claim`, so `engine.assess` caps it, and `outcome` says "AI suggestion". A `yes` is "AI suggestion: satisfied (quote, page): officer to confirm", never a plain green.
6. **Treats "not found" honestly.** `not_found` becomes an orange finding: "AI found no statement about … in the N passages searched (pages …)". It is never proof of absence.
7. **Says why it didn't run.** With no key or no model reply, the rule is red, and the reason names which.

## Where it runs

In part 1 (the pipeline), after all files are read and chunked: `ai_review.run_ai_checks(store, llm, cache_dir)`.

- The questions are the catalogue's rules of check type `ai`. There is one source of truth, so an officer can edit a question in the rules editor, and it is used on the next package build.
- Replies are cached on disk by hash of (model, prompt). A rebuild costs nothing, and an edited question asks again.
- The results are stored as facts:
  - record `ai_answer`, key `ai:<RULE-ID>`, with fields `answer`, `reason`, `n_passages`, `pages_searched`;
  - `quote_1` … `quote_3` (each with its own page and box, verified).

  Flat table: `ai_answers`.

## Rules

- New check type `ai`, with params `question`, `satisfied_when`, `docs` (doc types to search), `keywords` (at least 2), and optionally `k`.
- `check_ai` gives a hit for answer `no`, `partly`, `not_found` or `unsupported`.
- The message template uses `{answer_words}`, `{reason}` and `{evidence}`.

**31 rules, one per checklist item.** Each has a severity and quotes its clause from the checklist's source column:
- A7, A14, A15
- B3, B15
- C4, C6, C7, C8, C11
- D9
- E16
- G18, G19, G22, G23
- H6
- J3, J6, J12
- K2, K11
- L1, L7
- M7, M10
- R2, R5
- S14
- T1, T5

## Not in this batch

- **Vision** (counting signs, markings and barriers on drawings): the drawings are vector, and symbol counting needs testing on real sheets with the key. Later.
- **Judgement items with no text answer** (V1 "good for construction"): stay manual.

## Data leaving the machine

When a key is set, only the selected passages (about 12,000 characters per check, 31 checks) are sent to Google's Gemini API. Nothing else is sent: no files and no images. The user is told this before the first real run.
