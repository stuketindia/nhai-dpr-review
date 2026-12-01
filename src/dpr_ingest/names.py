"""The sheet names and table headings parsers look for, in one place, so a DPR that names them differently can be read
once a name is added: by an officer (approved names file) or, for one run, by the recovery agent (recovery.py).
With no added names the behaviour is exactly the built-in names'."""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

_RUN_ALIASES: contextvars.ContextVar[dict[str, tuple[str, ...]]] = contextvars.ContextVar("run_aliases", default={})
_APPROVED: dict[str, tuple[str, ...]] = {}


@lru_cache(maxsize=1)
def vocab() -> dict:
    return yaml.safe_load((Path(__file__).with_name("vocab_names.yaml")).read_text())


def keys() -> list[str]:
    return list(vocab())


def entry(key: str) -> dict:
    return vocab()[key]


def load_approved(path: Path | None) -> None:
    """Names an officer approved (key -> list of labels), used by every later build."""
    global _APPROVED
    _APPROVED = {}
    if path and Path(path).exists():
        data = yaml.safe_load(Path(path).read_text()) or {}
        _APPROVED = {k: tuple(str(x) for x in (v or [])) for k, v in data.items()
                     if k in vocab() or k.startswith("doc_type:")}


def approved_doctype(file_id: str) -> str | None:
    """The document kind an officer confirmed for this file (by its content fingerprint), if any."""
    v = _APPROVED.get(f"doc_type:{file_id}")
    return v[0] if v else None


def approved() -> dict[str, tuple[str, ...]]:
    return dict(_APPROVED)


def fingerprint() -> str:
    """Changes whenever an approved name changes, so cached parser output is not reused across vocabularies."""
    return hashlib.sha256(json.dumps(_APPROVED, sort_keys=True).encode()).hexdigest()[:10] if _APPROVED else ""


@contextlib.contextmanager
def using(aliases: dict[str, list[str] | tuple[str, ...]]):
    """Extra names for the duration of one re-read (the recovery agent's suggestion)."""
    token = _RUN_ALIASES.set({k: tuple(v) for k, v in aliases.items()})
    try:
        yield
    finally:
        _RUN_ALIASES.reset(token)


def extra(key: str) -> tuple[str, ...]:
    return _APPROVED.get(key, ()) + _RUN_ALIASES.get().get(key, ())


def label_regex(label: str) -> str:
    """A literal label as a pattern: spaces flexible, word edges where the label starts or ends with a letter/digit."""
    body = r"\s+".join(re.escape(p) for p in label.split())
    return (r"\b" if label[:1].isalnum() else "") + body + (r"\b" if label[-1:].isalnum() else "")


def patterns(key: str) -> list[re.Pattern]:
    e = entry(key)
    return [re.compile(p, re.I) for p in e.get("patterns", [])] + [re.compile(label_regex(a), re.I) for a in extra(key)]


def match(key: str, text: str) -> bool:
    return any(p.search(text or "") for p in patterns(key))


def sheet_names(key: str) -> list[str]:
    return list(entry(key).get("sheets", [])) + list(extra(key))


def find_sheet(wb, key: str):
    """The workbook's sheet for this key (case and stray spaces ignored), or KeyError."""
    have = {n.strip().lower(): n for n in wb.sheetnames}
    for name in sheet_names(key):
        n = have.get(name.strip().lower())
        if n is not None:
            return wb[n]
    raise KeyError(key)


def _norm(s) -> str:
    return " ".join(str(s or "").split()).lower()


def column_header(key: str, headers) -> str | None:
    """The header (as written) of the column this key names: a built-in name or an added one, equal after case and
    spacing are folded. None when the sheet has no such column."""
    want = {_norm(n) for n in list(entry(key).get("columns", [])) + list(extra(key))}
    return next((h for h in headers if _norm(h) in want), None)


def match_label(key: str, label: str) -> bool:
    """A schedule table column label: built-in patterns test the label with spaces removed, in lower case (as the
    schedule parser always has). An added name must appear whole in the label after case and spacing are folded:
    the parser joins stacked header cells ('Design Chainage (Km) From'), and earlier rules (from / to) win first."""
    squeezed = re.sub(r"\s+", "", str(label or "").lower())
    if squeezed and any(re.search(p, squeezed) for p in entry(key).get("patterns", [])):
        return True
    have = _norm(label)
    return any(a and a in have for a in (_norm(x) for x in extra(key)))
