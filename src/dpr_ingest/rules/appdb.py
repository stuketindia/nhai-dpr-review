"""App database: projects, versioned rules, project settings, runs, findings, reviews.

Kept apart from each project's package DB (part 1), so rule edits and officer decisions survive re-ingestion.
Rows are never updated in place except the `is_current` flag: every edit is a new version with who and why."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .model import Rule, flat_columns

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(project_id INTEGER PRIMARY KEY, name TEXT, folder TEXT, package_db TEXT,
  created_at TEXT, is_current INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS rules(id INTEGER PRIMARY KEY, rule_id TEXT, version INTEGER, body_json TEXT,
  enabled INTEGER, author TEXT, reason TEXT, created_at TEXT, is_current INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS rules_ver ON rules(rule_id, version);
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, project_id INTEGER, key TEXT, value_json TEXT,
  version INTEGER, author TEXT, reason TEXT, created_at TEXT, is_current INTEGER);
CREATE TABLE IF NOT EXISTS runs(run_id INTEGER PRIMARY KEY, project_id INTEGER, started_at TEXT, finished_at TEXT,
  triggered_by TEXT, rules_snapshot_json TEXT, counts_json TEXT);
CREATE TABLE IF NOT EXISTS findings(id INTEGER PRIMARY KEY, run_id INTEGER, project_id INTEGER, rule_id TEXT,
  rule_version INTEGER, severity TEXT, category TEXT, title TEXT, message TEXT, record_keys_json TEXT,
  fact_ids_json TEXT, values_json TEXT, limit_json TEXT, clause TEXT, clause_source TEXT, clause_page TEXT,
  suggested_fix TEXT, chainage_km REAL, doc_types_json TEXT, fingerprint TEXT, evidence_hash TEXT, created_at TEXT,
  confidence TEXT, confidence_reason TEXT);
CREATE INDEX IF NOT EXISTS findings_run ON findings(run_id);
CREATE TABLE IF NOT EXISTS rule_outcomes(id INTEGER PRIMARY KEY, run_id INTEGER, project_id INTEGER, rule_id TEXT,
  rule_version INTEGER, status TEXT, confidence TEXT, reason TEXT, checked INTEGER, skipped INTEGER,
  findings INTEGER);
CREATE INDEX IF NOT EXISTS outcomes_run ON rule_outcomes(run_id);
CREATE INDEX IF NOT EXISTS findings_fp ON findings(fingerprint);
CREATE TABLE IF NOT EXISTS reviews(fingerprint TEXT, project_id INTEGER, status TEXT, officer TEXT, note TEXT,
  edited_title TEXT, edited_message TEXT, edited_severity TEXT, evidence_hash TEXT, decided_at TEXT,
  PRIMARY KEY(fingerprint, project_id));
CREATE TABLE IF NOT EXISTS chat_messages(id INTEGER PRIMARY KEY, project_id INTEGER, officer TEXT, created_at TEXT,
  role TEXT, text TEXT, tags_json TEXT, status TEXT, citations_json TEXT, sources_json TEXT);
CREATE INDEX IF NOT EXISTS chat_project ON chat_messages(project_id, officer);
CREATE TABLE IF NOT EXISTS review_history(id INTEGER PRIMARY KEY, fingerprint TEXT, project_id INTEGER, status TEXT,
  officer TEXT, note TEXT, edited_title TEXT, edited_message TEXT, edited_severity TEXT, evidence_hash TEXT,
  decided_at TEXT);
"""

DEFAULT_SETTINGS = {"terrain": "plain_rolling", "ruling_speed": 100, "min_speed": 80,
                    "limits_km": None}  # None: taken from the project's package (the DPR's stated range)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _require(author: str, reason: str) -> None:
    if not str(author or "").strip():
        raise ValueError("an officer name is required")
    if not str(reason or "").strip():
        raise ValueError("a reason for the change is required")


class AppDB:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.q("PRAGMA table_info(findings)")}
        for c in ("confidence", "confidence_reason"):  # older app DBs
            if c not in cols:
                self.db.execute(f"ALTER TABLE findings ADD COLUMN {c} TEXT")
        self.lock = threading.RLock()  # ingestion / rule runs / writes take this

    def q(self, sql: str, params: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, params)]

    def x(self, sql: str, params: tuple = ()) -> int:
        with self.lock:
            return self.db.execute(sql, params).lastrowid

    # ---------------- rules ----------------
    def seed_rules(self, rules: list[Rule], author: str = "system") -> None:
        with self.lock:
            if self.q("SELECT COUNT(*) n FROM rules")[0]["n"]:
                return
            for r in rules:
                self._insert_rule(r.model_copy(update={"version": 1}), author, "seeded from IRC catalogue")

    def sync_catalogue(self, rules: list[Rule]) -> int:
        """Bring an existing app DB up to the shipped catalogue: add rules it doesn't have, and update rules
        whose current version is still the system's. A rule an officer has edited is never touched."""
        n = 0
        with self.lock:
            for r in rules:
                cur = self.q("SELECT version, author, body_json FROM rules WHERE rule_id=? AND is_current=1",
                             (r.rule_id,))
                if not cur:
                    if self.q("SELECT 1 FROM rules WHERE rule_id=?", (r.rule_id,)):
                        continue
                    self._insert_rule(r.model_copy(update={"version": 1}), "system", "added in a catalogue update")
                    n += 1
                    continue
                if cur[0]["author"] != "system":
                    continue
                old = Rule.model_validate_json(cur[0]["body_json"])
                if old.model_dump(exclude={"version"}) == r.model_dump(exclude={"version"}):
                    continue
                self._insert_rule(r.model_copy(update={"version": cur[0]["version"] + 1}), "system",
                                  "catalogue update")
                n += 1
        return n

    def _insert_rule(self, r: Rule, author: str, reason: str) -> int:
        self.db.execute("UPDATE rules SET is_current=0 WHERE rule_id=?", (r.rule_id,))
        self.db.execute("INSERT INTO rules(rule_id,version,body_json,enabled,author,reason,created_at,is_current) "
                        "VALUES(?,?,?,?,?,?,?,1)", (r.rule_id, r.version, r.model_dump_json(), int(r.enabled),
                                                    author, reason, now()))
        return r.version

    def current_rules(self, enabled_only: bool = False) -> list[Rule]:
        rows = self.q("SELECT body_json FROM rules WHERE is_current=1" + (" AND enabled=1" if enabled_only else "")
                      + " ORDER BY rule_id")
        return [Rule.model_validate_json(r["body_json"]) for r in rows]

    def rule(self, rule_id: str, version: int | None = None) -> Rule:
        sql, p = ("SELECT body_json FROM rules WHERE rule_id=? AND is_current=1", (rule_id,)) if version is None else \
            ("SELECT body_json FROM rules WHERE rule_id=? AND version=?", (rule_id, version))
        rows = self.q(sql, p)
        if not rows:
            raise KeyError(rule_id)
        return Rule.model_validate_json(rows[0]["body_json"])

    def rule_history(self, rule_id: str) -> list[dict]:
        return self.q("SELECT version, author, reason, created_at, body_json FROM rules WHERE rule_id=? "
                      "ORDER BY version DESC", (rule_id,))

    def save_rule(self, rule: Rule, author: str, reason: str) -> int:
        _require(author, reason)
        with self.lock:
            last = self.q("SELECT MAX(version) v FROM rules WHERE rule_id=?", (rule.rule_id,))[0]["v"] or 0
            return self._insert_rule(rule.model_copy(update={"version": last + 1}), author.strip(), reason.strip())

    def export_yaml(self) -> str:
        out = []
        for r in self.current_rules():
            d = r.model_dump(mode="json")
            d.pop("version", None)
            out.append(d)
        return yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=120)

    def import_yaml(self, text: str, author: str, reason: str) -> list[str]:
        _require(author, reason)
        changed = []
        loaded = [Rule.model_validate({**d, "version": 1}) for d in (yaml.safe_load(text) or [])]
        cols = flat_columns()
        problems = [f"{r.rule_id}: {e}" for r in loaded for e in r.validate_params(cols)]
        if problems:  # same checks as the Rules form; nothing is imported if any rule is invalid
            raise ValueError("; ".join(problems[:5]))
        for new in loaded:
            try:
                cur = self.rule(new.rule_id)
                same = cur.model_dump(exclude={"version"}) == new.model_dump(exclude={"version"})
            except KeyError:
                same = False
            if not same:
                self.save_rule(new, author, reason)
                changed.append(new.rule_id)
        return changed

    # ---------------- projects & settings ----------------
    # ---------- officer assistant (one conversation per project and officer)
    def add_chat(self, project_id: int, officer: str, role: str, text: str, tags: list[str], status: str = "",
                 citations: list | None = None, sources: dict | None = None) -> int:
        from datetime import datetime, timezone
        return self.x("INSERT INTO chat_messages(project_id, officer, created_at, role, text, tags_json, status, "
                      "citations_json, sources_json) VALUES(?,?,?,?,?,?,?,?,?)",
                      (project_id, officer, datetime.now(timezone.utc).isoformat(timespec="seconds"), role, text,
                       json.dumps(tags), status, json.dumps(citations or []), json.dumps(sources or {})))

    def chat(self, project_id: int, officer: str) -> list[dict]:
        rows = self.q("SELECT * FROM chat_messages WHERE project_id=? AND officer=? ORDER BY id", (project_id, officer))
        for r in rows:
            r["tags"] = json.loads(r.pop("tags_json") or "[]")
            r["citations"] = json.loads(r.pop("citations_json") or "[]")
            r["sources"] = json.loads(r.pop("sources_json") or "{}")
        return rows

    def clear_chat(self, project_id: int, officer: str) -> None:
        self.x("DELETE FROM chat_messages WHERE project_id=? AND officer=?", (project_id, officer))

    def add_project(self, name: str, folder: Path, package_db: Path, make_current: bool = True) -> int:
        with self.lock:
            if make_current or not self.current_project():
                self.db.execute("UPDATE projects SET is_current=0")
                make_current = True
            return self.x("INSERT INTO projects(name,folder,package_db,created_at,is_current) VALUES(?,?,?,?,?)",
                          (name, str(folder), str(package_db), now(), int(make_current)))

    def projects(self) -> list[dict]:
        return self.q("SELECT * FROM projects ORDER BY project_id")

    def current_project(self) -> dict | None:
        rows = self.q("SELECT * FROM projects WHERE is_current=1")
        return rows[0] if rows else None

    def project(self, project_id: int) -> dict:
        return self.q("SELECT * FROM projects WHERE project_id=?", (project_id,))[0]

    def set_current(self, project_id: int) -> None:
        with self.lock:
            self.db.execute("UPDATE projects SET is_current=(project_id=?)", (project_id,))

    def get_settings(self, project_id: int) -> dict:
        s = dict(DEFAULT_SETTINGS)
        for r in self.q("SELECT key, value_json FROM settings WHERE project_id=? AND is_current=1", (project_id,)):
            s[r["key"]] = json.loads(r["value_json"])
        if s.get("limits_km") is None:
            from ..project_limits import package_limits
            p = self.q("SELECT package_db FROM projects WHERE project_id=?", (project_id,))
            lim = package_limits(p[0]["package_db"]) if p and p[0]["package_db"] else None
            s["limits_km"] = list(lim) if lim else None
        return s

    def save_setting(self, project_id: int, key: str, value, author: str, reason: str) -> None:
        _require(author, reason)
        with self.lock:
            v = (self.q("SELECT MAX(version) v FROM settings WHERE project_id=? AND key=?", (project_id, key))[0]["v"]
                 or 0) + 1
            self.db.execute("UPDATE settings SET is_current=0 WHERE project_id=? AND key=?", (project_id, key))
            self.db.execute("INSERT INTO settings(project_id,key,value_json,version,author,reason,created_at,is_current)"
                            " VALUES(?,?,?,?,?,?,?,1)", (project_id, key, json.dumps(value), v, author, reason, now()))

    def settings_history(self, project_id: int) -> list[dict]:
        return self.q("SELECT key, value_json, version, author, reason, created_at FROM settings WHERE project_id=? "
                      "ORDER BY id DESC", (project_id,))
