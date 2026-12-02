# Officer assistant: one chat, optional tags, every answer cited to the documents

**Date:** 2 Dec 2026. **Asked for:** a chat assistant for the officer. The officer can tag a group, a document, a check or anything else to make the question specific; with no tag it is a general assistant. Both kinds live in one chat, and every answer links to facts from the documents. Built by Claude. The "my call" items were decided by me after the user said "lets build it"; the user can change them.

## Goals

- **One chat page** (`/assistant`) with an optional tag picker on each question:
  - **Document:** one file of the package.
  - **Group:** a rule category, for example Pavement, BOQ or Traffic.
  - **Check:** a rule.
  - **Finding:** one finding of the latest run.

  Several tags may be combined. No tag means the whole package.
- **Every claim in an answer carries a citation:**
  - `[P3]`: a text passage. The model's quote must be found, visible, on the cited page (the same check as the AI checks, `ai_review._verify_quote`).
  - `[F2]`: a verified fact (page and box, or sheet and cell).
  - `[X1]`: a finding.

  A citation the code cannot confirm is removed. If nothing survives, the reply says no answer could be backed by the documents and lists the passages it searched. Each citation links to the evidence: the page image with the box, or the fact card.
- **"Ask about this" links** on a finding and on a check open the chat with that tag set.
- **Answers can be read without a key.** Without `GEMINI_API_KEY` the chat still answers with what it retrieved (the top passages, facts and findings) and says so. A written answer needs the key.

## Non-goals and anti-goals

- No outside knowledge. **My call:** answers come only from this DPR package, its findings and the checks' own clause text. Reference codes in `references/` are not indexed in this version.
- The model never decides trust. Code picks the sources, numbers them, verifies every quote, and drops what does not verify.
- No silent pass. "Not found in the documents" is said plainly; a partly supported answer is marked as partly supported.

## Approach

**Approaches considered:**
- **Keyword retrieval over the existing FTS5 index, plus facts and findings, with Gemini writing the answer** (chosen). It works offline for retrieval and needs no new index or dependency. It can be tested on the real sample now.
- **Embeddings (Gemini) for meaning-based search.** Better on paraphrases, but needs the key, a per-DPR index, and cannot be tested without a key. **My call:** a later step, behind the same `retrieve` interface.
- **A generic chat over raw PDFs.** Rejected: it would drop the citation guarantee.

## Design

### `src/dpr_ingest/assistant.py`

**`Scope`** is parsed from tags `doc:<file_id>`, `group:<category>`, `check:<rule_id>` and `finding:<id>`. It resolves to:
- the allowed file_ids. A group or check gives the documents its rules name (`docs`, `doc`, `doc_types`, `doc_a`/`doc_b`, `target_doc`, or the table's documents); a finding gives its documents;
- the rule ids;
- the finding ids;
- the fact ids (a finding's evidence).

An empty scope means everything.

**`retrieve(st, findings, catalogue, question, scope)`** returns `Evidence(passages, facts, findings)`:
- **Passages:** FTS5 OR-query of the question's content words (stopwords and words under 3 characters dropped), bm25 order, restricted to the allowed files. Contents pages are skipped. Top 8.
- **Facts:** the scoped finding's own fact ids first. Then verified facts whose record type, field or raw value contains a question word, restricted to the allowed files. Top 10.
- **Findings:** those in scope, ranked by question words in title and message. Top 6. Under a check or finding tag, the rule's clause is included.

**`answer(st, llm, question, scope, history, ...)`** returns `Reply(status, text, citations, evidence)`:
- **No key:** status `sources_only`.
- **With a key:** one `ask_json` call. Sources are numbered P/F/X inside a marked block, labelled as data and not instructions, as in the AI checks. The last 3 turns are given as conversation context, never as evidence.
- **Reply shape:** `{"answer": "... [P2] ... [F1]", "citations": [{"id": "P2", "quote": "..."}], "not_found": false}`.
- **Verification:**
  - P quotes go through `_verify_quote`.
  - F and X ids must be among the sources given.
  - Markers in the text that point to dropped or unknown ids are removed.
- **Status:**
  - `answered`: every marker survives;
  - `partly`: some were dropped;
  - `not_found`: the model says so, or nothing survives.

### Storage

App DB table `chat_messages(id, project_id, officer, created_at, role, text, tags_json, status, citations_json)`. One conversation per project and officer, with a "Clear" button.

### Web

- `GET /assistant`: the chat log and the tag picker. The picker is a search box over Documents, Groups, Checks and Findings; picked tags show as chips with ×. `?tag=` pre-sets a tag.
- `POST /assistant/ask`: runs the question and redirects back.
- `POST /assistant/clear`: clears the conversation.
- A navigation item "Assistant". "Ask about this" links on the finding detail and on the Checks rows.
- Each citation in the answer has its source under it: the file and page (or sheet and cell), the quote or value, and a link. A passage's link is a new viewer route `/data/area?file_id=&page=&x0=&y0=&x1=&y1=`, which renders the page with that box. The file must be registered and the box is clamped to the page.

## Tests (real sample, fake model)

- **Retrieval, no tag:** "what is the design traffic in msa" finds the Pavement Design Report passage and the `design_traffic_msa` fact.
- **Retrieval with a tag:** a `doc:` tag returns only that file's passages; a `check:` tag returns that rule's findings and documents.
- **Answer checking:**
  - a fake model's real quote is kept, a made-up quote is dropped, and an unknown id is removed (status `partly`);
  - an answer with no surviving citation is `not_found`;
  - no key gives `sources_only`.
- **Prompt:** passages are inside the data block, and an instruction inside a passage does not change the reply handling.
- **Web:** ask without a key and with a fake model; tag pre-set from a finding; clear; the area render route refuses an unknown file.
