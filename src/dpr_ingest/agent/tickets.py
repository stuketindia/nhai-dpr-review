"""Tickets: values we may have *read* wrongly. Never opened for questions about the DPR's content."""
from __future__ import annotations

import json
from dataclasses import dataclass

from ..models import Fact
from ..store import Store

READING_REASONS = ("text_not_in_bbox_near", "single_read", "table_shape")
READING_PREFIXES = ("implausible_",)  # an odd value is re-read once; if the reading holds, it is "confirmed"
NOT_OURS = ("out_of_project_limits",)  # these describe the DPR, not our reading


@dataclass
class Ticket:
    id: int
    fact: Fact
    fact_id: int | None
    rejection_id: int | None
    reason: str


def _is_reading_problem(reason: str) -> bool:
    return reason not in NOT_OURS and (reason in READING_REASONS or reason.startswith(READING_PREFIXES))


def _fact_from_row(st: Store, row: dict) -> Fact:
    srcs = st.sources(row["id"])
    return Fact(record_type=row["record_type"], record_key=row["record_key"], field=row["field"],
                value_raw=row["value_raw"], value_norm=row["value_norm"], unit=row["unit"],
                sources=[{k: s[k] for k in ("file_id", "file_name", "doc_type", "page", "sheet", "cell", "slide",
                                            "section", "table_id", "row", "col", "text_snippet")}
                         | ({"bbox": (s["x0"], s["y0"], s["x1"], s["y1"])} if s["x0"] is not None else {})
                         for s in srcs],
                method=row["method"], verification=row["verification"], reason=row["reason"] or "",
                chainage_system=row["chainage_system"], inputs=row["inputs"], extractor_ver=row["extractor_ver"])


def open_tickets(st: Store) -> list[Ticket]:
    """Create (once) and return open tickets for reading problems in facts and rejections."""
    existing = {(r["fact_id"], r["rejection_id"]) for r in st.query("SELECT fact_id, rejection_id FROM tickets")}
    for row in st.facts(verification="needs_check"):
        if _is_reading_problem(row["reason"] or "") and (row["id"], None) not in existing:
            st.db.execute("INSERT INTO tickets(fact_id, file_id, field, value_raw, reason, status) VALUES(?,?,?,?,?,?)",
                          (row["id"], st.sources(row["id"])[0]["file_id"], row["field"], row["value_raw"],
                           row["reason"], "open"))
    for rej in st.query("SELECT * FROM rejections WHERE reason='text_not_in_bbox'"):
        payload = json.loads(rej["payload_json"] or "{}")
        if payload.get("sources") and (None, rej["id"]) not in existing:
            st.db.execute("INSERT INTO tickets(rejection_id, file_id, field, value_raw, reason, status) "
                          "VALUES(?,?,?,?,?,?)", (rej["id"], rej["file_id"], rej["field"], rej["value_raw"],
                                                  rej["reason"], "open"))
    st.commit()
    out = []
    for t in st.query("SELECT * FROM tickets WHERE status='open' ORDER BY id"):
        if t["fact_id"]:
            fact = _fact_from_row(st, st.fact(t["fact_id"]))
        else:
            fact = Fact.model_validate(json.loads(st.query("SELECT payload_json FROM rejections WHERE id=?",
                                                           (t["rejection_id"],))[0]["payload_json"]))
        out.append(Ticket(id=t["id"], fact=fact, fact_id=t["fact_id"], rejection_id=t["rejection_id"],
                          reason=t["reason"]))
    return out
