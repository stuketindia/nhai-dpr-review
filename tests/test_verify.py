from conftest import find
from dpr_ingest.models import Fact, Source, DocType, Method, Verification as V, ChainageSystem
from dpr_ingest.verify import verify, VerifyContext

BBOX_130250 = (84.74, 285.76, 127.46, 299.04)


def ctx_for(sample, **paths):
    return VerifyContext(paths={k: find(sample, v) for k, v in paths.items()})


def pdf_fact(raw, bbox=BBOX_130250, field="ch_km", norm=None, system=ChainageSystem.design, method=Method.table_parse):
    return Fact(record_type="structure", record_key="k", field=field, value_raw=raw, value_norm=norm,
                sources=[Source(file_id="B", file_name="Schedule B", doc_type=DocType.schedule_b, page=11, bbox=bbox)],
                method=method, chainage_system=system, extractor_ver="t")


def test_text_in_bbox_pass(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    assert verify(pdf_fact("130+250", norm=130.25), c).verification == V.verified


def test_text_in_bbox_fail(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    out = verify(pdf_fact("130+520", norm=130.52), c)
    assert out.verification == V.failed and out.reason == "text_not_in_bbox"


def test_text_near_bbox_needs_check(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    x0, y0, x1, y1 = BBOX_130250
    out = verify(pdf_fact("130+250", bbox=(x0 + 6, y0 + 6, x1 - 6, y1 - 6), norm=130.25), c)
    assert out.verification == V.needs_check and out.reason == "text_not_in_bbox_near"


def test_excel_cell(sample):
    c = ctx_for(sample, C="Curve Reports NH-753B.xlsx")
    def f(raw):
        return Fact(record_type="h_curve", record_key="k", field="radius_m", value_raw=raw, value_norm=8696.348,
                    sources=[Source(file_id="C", file_name="Curve", doc_type=DocType.curve_report,
                                    sheet="HCR Data ", cell="J3")], method=Method.excel_cell, extractor_ver="t")
    assert verify(f("8696.348m"), c).verification == V.verified
    bad = verify(f("8696.384m"), c)
    assert bad.verification == V.failed and bad.reason == "cell_mismatch"


def test_plausibility_limits(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    c.limits = (116.67, 172.9)  # the range the pipeline reads from this DPR's title lines
    out = verify(pdf_fact("130+250", norm=180.0), c)
    assert out.verification == V.needs_check and out.reason == "out_of_project_limits"
    assert verify(pdf_fact("130+250", norm=180.0, system=ChainageSystem.existing), c).verification == V.verified


def test_implausible_span(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    out = verify(pdf_fact("130+250", field="total_span_m", norm=500.0, system=None), c)
    assert out.verification == V.needs_check and out.reason == "implausible_total_span_m"


def test_derived_follows_inputs(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    f = pdf_fact("130+250", field="total_span_m", norm=20.0, system=None, method=Method.derived)
    f.inputs = ["k|span_arrangement"]
    c.input_status = {"k|span_arrangement": V.needs_check}
    assert verify(f, c).verification == V.needs_check
    c.input_status = {"k|span_arrangement": V.verified}
    assert verify(f, c).verification == V.verified


def test_single_read_vision(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    out = verify(pdf_fact("130+250", norm=130.25, method=Method.vision), c)
    assert out.verification == V.needs_check and out.reason == "single_read"


def test_unparseable_number_is_not_verified(sample):
    c = ctx_for(sample, B="Schedule B (NH-753B).pdf")
    out = verify(pdf_fact("130+250", norm=None), c)  # e.g. parse_chainage failed
    assert out.verification == V.needs_check and out.reason == "unparseable"


def test_text_match_respects_token_boundaries():
    from dpr_ingest.verify import text_found
    assert not text_found("130+2500", "130+250")
    assert not text_found("100 km/h", "10")
    assert not text_found("5.50", "5.5")
    assert text_found("1 x 20 m", "1 x 20")
    assert text_found("R = 360.000 m", "R = 360.000 m")
    assert text_found("1x20", "1 x 20")
