# Instructions for coding agents (Codex and others)

This repo is an AI-assisted DPR (Detailed Project Report) review tool for NHAI. It reads a DPR package (PDFs, PowerPoint, Excel, KMZ), extracts facts with citations, runs review rules, and shows each check as green / orange / red with a reason.

**Before any work, read [docs/codex/README.md](docs/codex/README.md).** It holds the rules every change must follow, how the code is laid out, and the step-by-step recipe for adding a check. Each batch of work has its own file in `docs/codex/` (batch-3 … batch-7).

The non-negotiable rules, in short:
1. **Nothing specific to one DPR in `src/`:** no NH-753B numbers, chainages, names, sheet names or page numbers. Tests may use NH-753B values; product code may not.
2. **Every value cites where it came from** (page + box, slide + cell, sheet + cell) and passes `verify_all`.
3. **Never a silent pass.** Data not found gives red ("not found"). Partly checked gives orange. A judgement call gives orange.
4. **No invented standards.** Every limit quotes a clause from `references/` or the checklist. If you cannot confirm a limit, ship the rule with `enabled: false` and say "limits to confirm".
5. **TDD on the real sample** (`data/extracted/`, local only). Write the failing test first, watch it fail, then write the code.
6. Run the **full suite** before opening a PR (`uv run pytest -q`, about 17 minutes). One batch per PR.
