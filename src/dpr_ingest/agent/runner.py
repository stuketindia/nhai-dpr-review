"""Exception-handling agent: works through reading tickets, logs every step, never invents a value.

Outcomes:
  resolved   - a candidate found by a tool verifies; stored as a NEW fact, the old one is marked superseded
  confirmed  - a re-read finds the same value at the same place: our reading was right, the value stays
               flagged for the officer / part 2 (e.g. an unusually large radius)
  unresolved - nothing verified within max_attempts: goes to the officer
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from ..models import Fact, Verification
from ..normalize import parse_chainage, parse_quantity
from ..store import Store
from ..verify import CHAINAGE_FIELDS, VerifyContext, verify
from .tickets import Ticket, open_tickets
from .tools import Candidate, Toolbox

TEXT_FIELDS = {"remarks", "description", "structure_name", "tcs_code", "crossing_type", "status", "provision",
               "structure_type", "type", "unit", "morth_ref", "item_ref", "label", "min_radius_ref",
               "transition_table", "deflection"}
FIXED_ORDER = [("reread_bbox", {"pad": 8}), ("reparse_table", {"strategy": "text"}), ("neighbour_pages", {}),
               ("excel_neighbours", {})]


@dataclass
class Resolution:
    status: str
    new_fact_id: int | None = None
    note: str = ""


def _renormalise(f: Fact, raw: str):
    if f.field in CHAINAGE_FIELDS:
        return parse_chainage(raw)
    if f.field in TEXT_FIELDS:
        return raw
    if f.value_raw == raw:
        return f.value_norm
    num, _ = parse_quantity(raw)
    return num


def _candidate_fact(t: Ticket, c: Candidate) -> Fact:
    f = t.fact
    return f.model_copy(update={"value_raw": c.value_raw, "value_norm": _renormalise(f, c.value_raw),
                                "sources": [c.source], "method": c.method,
                                "reason": ("double_read " if "double_read" in c.evidence else "") + f"agent:ticket#{t.id}",
                                "verification": Verification.needs_check}, deep=True)


def _log(st: Store, t: Ticket, n: int, tool: str, args: dict, cands: list[Candidate], note: str) -> None:
    st.db.execute("INSERT INTO ticket_attempts(ticket_id,n,tool,args_json,candidates_json,note) VALUES(?,?,?,?,?,?)",
                  (t.id, n, tool, json.dumps(args), json.dumps([c.brief() for c in cands]), note))
    st.commit()


def _finish(st: Store, t: Ticket, res: Resolution) -> Resolution:
    st.db.execute("UPDATE tickets SET status=?, resolution_fact_id=? WHERE id=?", (res.status, res.new_fact_id, t.id))
    st.commit()
    return res


def _same_value(t: Ticket, c: Candidate) -> bool:
    a, b = " ".join(t.fact.value_raw.split()), " ".join(c.value_raw.split())
    if a == b or a.replace(" ", "") == b.replace(" ", ""):
        return True
    na, nb = t.fact.value_norm, _renormalise(t.fact, c.value_raw)
    return (isinstance(na, (int, float)) and isinstance(nb, (int, float)) and not isinstance(na, bool)
            and abs(na - nb) <= 1e-9 * max(1.0, abs(na)))


def _accept(st: Store, t: Ticket, c: Candidate, ctx: VerifyContext) -> Resolution | None:
    """The agent may only RE-LOCATE the value it was given (find the same value at a place where it really is).
    A different value is never accepted: that would be the agent deciding what the DPR says."""
    if not _same_value(t, c):
        return None
    nf = verify(_candidate_fact(t, c), ctx)
    s0 = t.fact.sources[0]
    same_place = c.source.cell == s0.cell and c.source.page == s0.page and c.source.sheet == s0.sheet
    if t.reason.startswith("implausible_"):
        # the reading was right if we find the same value again; the oddness is for the officer, not us
        if same_place and nf.reason.startswith("implausible_"):
            return Resolution("confirmed", None, f"re-read gives the same value {c.value_raw!r}; left flagged")
        return None
    if nf.verification == Verification.verified:
        new_id = st.add_fact(nf)
        if t.fact_id:
            st.db.execute("UPDATE facts SET superseded_by=? WHERE id=?", (new_id, t.fact_id))
            st.commit()
        return Resolution("resolved", new_id, f"re-located {c.cand_id}: same value {c.value_raw!r}")
    return None


def _prompt(t: Ticket, box: Toolbox, history: list[dict]) -> str:
    s = t.fact.sources[0]
    return (f"You fix READING errors in values extracted from a highway DPR. You never fix the DPR itself.\n"
            f"Ticket: field={t.fact.field} value_read={t.fact.value_raw!r} problem={t.reason}\n"
            f"Source: {s.file_name} page={s.page} sheet={s.sheet} cell={s.cell} section={s.section!r}\n"
            f"Tools: {json.dumps(Toolbox.TOOLS)}\nCandidates so far: {json.dumps([c.brief() for c in box.found.values()])}\n"
            f"History: {json.dumps(history)}\n"
            'Reply with JSON only: {"tool": name, "args": {...}, "reason": short text}. '
            "Choose only a cand_id listed above. If unsure, give_up.")


def resolve(t: Ticket, st: Store, ctx: VerifyContext, llm=None, max_attempts: int = 3) -> Resolution:
    box = Toolbox(t, ctx, llm)
    if llm is None or not hasattr(llm, "agent_step"):
        for n, (tool, args) in enumerate(FIXED_ORDER, start=1):
            cands = box.call(tool, args)
            for c in cands:
                res = _accept(st, t, c, ctx)
                if res:
                    _log(st, t, n, tool, args, cands, res.note)
                    return _finish(st, t, res)
            _log(st, t, n, tool, args, cands, "no candidate verified")
        return _finish(st, t, Resolution("unresolved", note="fixed re-read order exhausted"))

    history: list[dict] = []
    for n in range(1, max_attempts + 1):
        try:
            step = llm.agent_step(_prompt(t, box, history), history) or {}
        except Exception as exc:  # model unavailable: hand the ticket to the officer
            _log(st, t, n, "model_error", {}, [], f"{type(exc).__name__}: {str(exc)[:150]}")
            st.log("llm", "error", f"agent ticket {t.id}: {exc}")
            return _finish(st, t, Resolution("unresolved", note="model error"))
        tool, args, why = step.get("tool"), step.get("args") or {}, step.get("reason", "")
        if tool == "give_up":
            _log(st, t, n, tool, args, [], f"model gave up: {why}")
            return _finish(st, t, Resolution("unresolved", note=why))
        if tool == "choose":
            c = box.found.get(str(args.get("cand_id")))
            if c is None:
                note = f"refused: {args.get('cand_id')!r} was not returned by any tool"
                _log(st, t, n, tool, args, [], note); history.append({"tool": tool, "result": note}); continue
            res = _accept(st, t, c, ctx)
            if res:
                _log(st, t, n, tool, args, [c], f"{res.note} — model: {why}")
                return _finish(st, t, res)
            note = (f"{c.cand_id} refused: only the same value may be re-located" if not _same_value(t, c)
                    else f"{c.cand_id} did not verify at its cited place")
            _log(st, t, n, tool, args, [c], note); history.append({"tool": tool, "result": note}); continue
        try:
            cands = box.call(str(tool), args)
        except ValueError as exc:
            cands, why = [], f"{exc}"
        _log(st, t, n, str(tool), args, cands, why)
        history.append({"tool": tool, "args": args, "candidates": [c.brief() for c in cands]})
    return _finish(st, t, Resolution("unresolved", note=f"no verified choice in {max_attempts} attempts"))


def run_agent(st: Store, ctx: VerifyContext, llm=None) -> dict:
    summary = {"opened": 0, "resolved": 0, "confirmed": 0, "unresolved": 0}
    for t in open_tickets(st):
        summary["opened"] += 1
        summary[resolve(t, st, ctx, llm).status] += 1
    return summary
