"""One command: folder of DPR files -> verified facts, flat tables, links, chunks, coverage report."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import llm as L
from .coverage import coverage, write_reports
from .inventory import FileInfo, scan
from .link import link_all
from .models import Chunk, DocType, Fact, Method, Verification
from .parsers.excel_cost import parse_cost_estimate, tie_sheet_counts
from .parsers.excel_measure import parse_layer_measures, parse_qty_traces
from .parsers.excel_curves import parse_curve_report, parse_widening_ref
from .parsers.alignment import parse_kmz_markers
from .parsers.other import kmz_points, pptx_chunks
from .parsers.summary import parse_cost_lines, parse_feature_counts
from .parsers.cost_batch import (parse_cost_batch, parse_pptx_table_totals, parse_normative, parse_economic_cost)
from .parsers.pdf_drawings import (parse_plan_profile, parse_pp_features, parse_pp_structures, parse_rf_facilities,
                                   parse_tcs_layers, parse_tcs_sections)
from .parsers.pdf_tables import (parse_deviation_list, parse_facilities, parse_junction_counts, parse_junctions, parse_range_tables, parse_schedule_structures,
                                 parse_table_totals, parse_tcs_schedule_pdf)
from .parsers.pdf_text import chunks
from .parsers.completeness import parse_drawing_sheets, parse_existing_row_lengths, parse_report_items
from .parsers.counts import facility_counts, structure_counts, tcs_covered_length
from .parsers.environment import parse_env_lengths
from .parsers.land_status import parse_la_notifications
from .parsers.pavement_rules import irc37_requirements
from .parsers.rail_crossings import parse_rail_crossings
from .parsers.traffic_survey import (cbr_basis, parse_base_traffic, parse_traffic_stations, parse_vdf_survey,
                                     parse_vdf_used, projection_span, survey_summary)
from .project_limits import choose_limits, limit_facts, range_lengths
from .recovery import classify_unknown, missing, recover
from .parsers.project_facts import parse_clearances, parse_land, parse_lengths, parse_toll_gaps
from .parsers.symbols import parse_drawn_signs, parse_sign_schedule
from .parsers.pdf_traffic import (parse_code_citations, parse_main_report_params, parse_msa_tables,
                                  parse_pavement_design, parse_pcu_projection)
from .store import Store
from .verify import VerifyContext, verify

CACHE_VERSION = "41"  # signs read from drawings by shape and colour; sign schedule totals
PARSERS = {
    DocType.curve_report: lambda fi: parse_curve_report(fi) + parse_widening_ref(fi),
    DocType.tcs_drawing: lambda fi: parse_tcs_sections(fi) + parse_tcs_layers(fi),
    DocType.cost_estimate: lambda fi: tie_sheet_counts(parse_cost_estimate(fi) + parse_qty_traces(fi)
                                                       + parse_layer_measures(fi) + parse_cost_batch(fi))
                                    + parse_sign_schedule(fi),
    DocType.tcs_schedule: lambda fi: _tcs_schedule(fi),
    DocType.schedule_a: lambda fi: parse_schedule_structures(fi) + parse_range_tables(fi) + parse_table_totals(fi),
    DocType.schedule_b: lambda fi: _counted(fi, parse_schedule_structures(fi) + parse_range_tables(fi)
                                            + parse_table_totals(fi) + parse_junctions(fi)),
    DocType.schedule_d: lambda fi: parse_range_tables(fi) + parse_deviation_list(fi) + parse_table_totals(fi),
    DocType.traffic_report: lambda fi: _traffic_report(fi),
    DocType.pavement_report: lambda fi: _pavement_report(fi),
    DocType.main_report: lambda fi: (parse_main_report_params(fi) + parse_code_citations(fi) + parse_junctions(fi)
                                     + parse_junction_counts(fi) + parse_feature_counts(fi) + parse_cost_batch(fi)
                                     + parse_economic_cost(fi) + parse_table_totals(fi) + _project_facts(fi) + parse_existing_row_lengths(fi)
                                     + parse_base_traffic(fi) + parse_env_lengths(fi) + parse_la_notifications(fi)
                                     + parse_rail_crossings(fi)),
    DocType.presentation: lambda fi: (parse_feature_counts(fi) + parse_cost_batch(fi) + _project_facts(fi)
                                      + parse_pptx_table_totals(fi) + parse_normative(fi) + parse_base_traffic(fi) + parse_env_lengths(fi) + parse_la_notifications(fi)
                                      + parse_rail_crossings(fi)),
    DocType.alignment: parse_kmz_markers,
    DocType.road_furniture: lambda fi: _counted(fi, parse_plan_profile(fi) + parse_rf_facilities(fi)) + parse_drawn_signs(fi),
    DocType.schedule_c: lambda fi: _counted(fi, parse_facilities(fi) + parse_range_tables(fi) + parse_table_totals(fi)),
    DocType.plan_profile: lambda fi: _counted(fi, parse_plan_profile(fi) + parse_pp_structures(fi) + parse_pp_features(fi)
                                     + parse_drawing_sheets(fi)),
}

# All PDFs can contain a separately titled drawing; retain existing parser outputs unchanged.
for _doc in DocType:
    _previous = PARSERS.get(_doc)
    PARSERS[_doc] = (lambda fi, previous=_previous:
                    (previous(fi) if previous else []) + parse_report_items(fi))


def _tcs_schedule(fi: FileInfo) -> list[Fact]:
    facts = parse_tcs_schedule_pdf(fi) + parse_table_totals(fi)
    return facts + tcs_covered_length(fi, facts)


def _counted(fi: FileInfo, facts: list[Fact]) -> list[Fact]:
    """A document's records plus its counts of structures and facilities (compared with the stated counts)."""
    return facts + structure_counts(fi, facts) + facility_counts(fi, facts)


def _traffic_report(fi: FileInfo) -> list[Fact]:
    base = parse_msa_tables(fi) + parse_pcu_projection(fi) + parse_code_citations(fi)
    stations = parse_traffic_stations(fi)
    return (base + stations + survey_summary(fi, stations) + parse_vdf_survey(fi) + parse_vdf_used(fi)
            + projection_span(fi, base) + parse_rail_crossings(fi))


def _pavement_report(fi: FileInfo) -> list[Fact]:
    base = parse_msa_tables(fi) + parse_pavement_design(fi) + parse_code_citations(fi)
    return (base + parse_vdf_survey(fi) + parse_vdf_used(fi) + projection_span(fi, base) + cbr_basis(fi, base)
            + irc37_requirements(fi, base))


def _project_facts(fi: FileInfo) -> list[Fact]:
    return parse_land(fi) + parse_lengths(fi) + parse_toll_gaps(fi) + parse_clearances(fi)


_CODE_FP: str | None = None


def code_fingerprint() -> str:
    """A short hash of the package's own code and vocabulary files: a parse cache written by other code (another
    branch, an older release) is never reused, even when CACHE_VERSION was not bumped."""
    global _CODE_FP
    if _CODE_FP is None:
        import hashlib
        h = hashlib.sha256()
        root = Path(__file__).parent
        for f in sorted(p for p in root.rglob("*") if p.suffix in (".py", ".yaml") and "__pycache__" not in p.parts):
            h.update(str(f.relative_to(root)).encode())
            h.update(f.read_bytes())
        _CODE_FP = h.hexdigest()[:12]
    return _CODE_FP


def _cached(cache: Path, fi: FileInfo, name: str, fn):
    from . import names
    fp = names.fingerprint()  # officer-approved names change what parsers read
    p = cache / (f"{fi.file_id}.{fi.doc_type.value}.{name}.v{CACHE_VERSION}.{code_fingerprint()}"
                 f"{'.' + fp if fp else ''}.json")
    if p.exists():
        return json.loads(p.read_text())
    data = fn()
    cache.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))
    return data


def _parse(fi: FileInfo, cache: Path) -> list[Fact]:
    fn = PARSERS.get(fi.doc_type)
    if fn is None:
        return []
    data = _cached(cache, fi, "facts", lambda: [f.model_dump(mode="json") for f in fn(fi)])
    return [Fact.model_validate(d) for d in data]


def _chunks(fi: FileInfo, cache: Path) -> list[Chunk]:
    if fi.ext == ".pdf":
        make = lambda: [c.model_dump(mode="json") for c in chunks(fi)]
    elif fi.ext == ".pptx":
        make = lambda: [c.model_dump(mode="json") for c in pptx_chunks(fi)]
    elif fi.doc_type == DocType.alignment:
        def make():
            pts = kmz_points(fi)
            return [Chunk(file_id=fi.file_id, section="Alignment", text=f"Alignment {fi.name}: {len(pts)} points, "
                          f"start {pts[0] if pts else None}, end {pts[-1] if pts else None}").model_dump(mode="json")]
    else:
        return []
    return [Chunk.model_validate(d) for d in _cached(cache, fi, "chunks", make)]


def verify_all(facts: list[Fact], ctx: VerifyContext) -> list[Fact]:
    """Non-derived first, then derived facts in dependency order (a value derived from another derived value is
    checked after it), so each derived fact sees its inputs' final status."""
    out = [verify(f, ctx) for f in facts if f.method != Method.derived]
    ctx.input_status = {f"{f.record_key}|{f.field}": f.verification for f in out}
    pending = [f for f in facts if f.method == Method.derived]
    while pending:
        waiting = {f"{f.record_key}|{f.field}" for f in pending}
        ready = [f for f in pending if not any(ref in waiting and ref != f"{f.record_key}|{f.field}"
                                               for ref in f.inputs)]
        if not ready:  # a cycle: verify the rest as they are (they come out needs_check)
            ready = pending
        for f in ready:
            v = verify(f, ctx)
            ctx.input_status[f"{f.record_key}|{f.field}"] = v.verification
            out.append(v)
        done = {id(f) for f in ready}
        pending = [f for f in pending if id(f) not in done]
    return out


def run(folder: Path, db: Path, out_dir: Path = Path("out"), use_llm: bool = True, agent=None) -> dict:
    t0 = time.time()
    folder, db, out_dir = Path(folder), Path(db), Path(out_dir)
    cache = out_dir / "cache"
    if db.exists():
        db.unlink()
    st = Store(db)
    st.init_schema()
    llm = L.get_llm() if use_llm else None
    llm_status = "used" if llm else ("skipped_no_key" if use_llm else "disabled")
    st.log("llm", llm_status)

    llm_errors = 0

    def llm_failed(where: str, exc: Exception) -> None:
        nonlocal llm_errors
        llm_errors += 1
        st.log("llm", "error", f"{where}: {type(exc).__name__}: {str(exc)[:200]}")

    from . import names
    names.load_approved(out_dir / "approved_names.yaml")
    missing_expected: list[dict] = []
    files = scan(folder)
    ctx = VerifyContext(paths={f.file_id: f.path for f in files})
    # the project's design chainage range, as the DPR states it (no range stated: no range check)
    raw_limits = [f for fi in files for f in limit_facts(fi)]
    limit_facts_ = verify_all(raw_limits + range_lengths(raw_limits), ctx)  # ranges and the lengths they imply
    ctx.limits = choose_limits(limit_facts_)
    st.log("limits", "read" if ctx.limits else "not_stated", json.dumps(ctx.limits))
    for f in limit_facts_:
        if f.verification != Verification.failed:
            st.add_fact(f, commit=False)
    st.commit()
    unreadable: list[dict] = []
    for fi in files:
        # 0. a file no rule could classify: the AI may name its kind, kept only if that kind's parser verifies
        recovered_type: list[Fact] | None = None
        if llm and fi.doc_type == DocType.unknown:
            try:
                dt, marked, sugg = classify_unknown(fi, llm, ctx, cache / "recovery")
                if sugg:
                    st.add_alias_suggestion(sugg)
                if dt is not None:
                    fi.doc_type, recovered_type = dt, marked
            except Exception as exc:
                llm_failed(f"classify {fi.name}", exc)
        st.add_file(fi.file_id, fi.path, fi.name, fi.doc_type.value, fi.sha256, fi.pages, len(fi.text_pages),
                    json.dumps({"scanned_pages": fi.scanned_pages, "sheets": fi.sheets}))
        # 1. facts from deterministic parsers, each re-verified against its source
        parsed = recovered_type if recovered_type is not None else verify_all(_parse(fi, cache), ctx)
        for f in parsed:
            if f.verification == Verification.failed:
                st.reject(fi.file_id, f.field, f.value_raw, f.reason, f.model_dump(mode="json"))
            else:
                st.add_fact(f, commit=False)
        st.commit()
        # 1b. data this document should have given but did not (a sheet or heading named differently?)
        kept = [f for f in parsed if f.verification != Verification.failed]
        if llm and recovered_type is None:  # missing record types, and columns a found sheet lacks
            try:
                found, suggestions = recover(fi, kept, llm, ctx, cache / "recovery")
                for f in found:
                    st.add_fact(f, commit=False)
                for s in suggestions:
                    st.add_alias_suggestion(s)
                st.commit()
                kept += found
            except Exception as exc:
                llm_failed(f"recovery {fi.name}", exc)
        for m in missing(fi, kept):
            missing_expected.append({"file": fi.name, "doc_type": fi.doc_type.value, "record_type": m.record_type,
                                     "name_key": m.key})
        # 2. search chunks
        chs = _chunks(fi, cache)
        for c in chs:
            st.add_chunk(c, commit=False)
        st.commit()
        # 3. AI: prose claims (main report) and picture pages
        if llm and fi.doc_type == DocType.main_report:
            for c in chs:
                if c.section and L.PROSE_SECTIONS.search(c.section):
                    try:
                        claims = llm.extract_claims(c.text, ", ".join(sorted(L.ALLOWED_FIELDS)))
                    except Exception as exc:  # API down / quota: keep going without this chunk's claims
                        llm_failed(f"claims {fi.name} p{c.page}", exc)
                        continue
                    facts, rejected = L.claims_to_facts(c, claims if isinstance(claims, list) else [], fi)
                    for f in verify_all(facts, ctx):
                        (st.add_fact(f) if f.verification != Verification.failed
                         else st.reject(fi.file_id, f.field, f.value_raw, f.reason, {}))
                    for r in rejected:
                        st.reject(fi.file_id, r["field"], r["value_raw"], r["reason"], r)
        for p in fi.scanned_pages:
            if llm:
                try:
                    st.add_chunk(L.ocr_scanned_page(fi, p, llm))
                    continue
                except Exception as exc:
                    llm_failed(f"ocr {fi.name} p{p}", exc)
            unreadable.append({"file": fi.name, "page": p})
        st.log("file", "done", fi.name)

    extra = {}
    if agent is not None:  # exception-handling agent (Task 15) works on reading problems before tables are built
        try:
            extra["tickets"] = agent(st, ctx, llm)
        except Exception as exc:
            llm_failed("agent", exc)
    if llm:  # AI checks: questions code cannot answer, kept only with quotes found on the page (ai_review.py)
        from .ai_review import run_ai_checks
        try:
            extra["ai_checks"] = run_ai_checks(st, llm, cache / "ai", model_name=getattr(llm, "model", ""))
        except Exception as exc:
            llm_failed("ai checks", exc)
    if llm and llm_errors:
        llm_status = "partial_error"
        extra["llm_errors"] = llm_errors
        st.log("llm", llm_status, f"{llm_errors} AI call(s) failed")
    extra["missing_expected"] = missing_expected
    st.build_flat_tables()
    link_all(st)
    ctx.close()
    extra["elapsed_s"] = round(time.time() - t0, 1)
    cov = coverage(st, unreadable, llm_status, extra)
    write_reports(cov, out_dir)
    return cov
