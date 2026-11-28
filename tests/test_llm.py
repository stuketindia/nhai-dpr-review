import pytest
from conftest import find
from dpr_ingest import llm as L
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Chunk
from dpr_ingest.parsers.pdf_text import chunks


class FakeLLM:
    def __init__(self, claims=None, ocr_texts=None):
        self.claims, self.ocr_texts, self.calls = claims or [], list(ocr_texts or []), 0

    def extract_claims(self, text, schema_hint):
        return self.claims

    def ocr_page(self, png):
        self.calls += 1
        return self.ocr_texts.pop(0)


def test_no_key_skips_llm(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert L.get_llm() is None


@pytest.fixture(scope="module")
def main_report(sample):
    fi = inspect(find(sample, "*Main Report*.pdf"))
    chs = [c for c in chunks(fi) if "design speed" in c.text.lower()]
    assert chs, "expected a chunk mentioning design speed"
    return fi, chs[0]


def test_claim_not_in_source_rejected(main_report):
    fi, ch = main_report
    assert "987.65" not in ch.text
    facts, rejected = L.claims_to_facts(ch, [{"field": "design_speed_kmph", "value_raw": "987.65"}], fi)
    assert facts == [] and len(rejected) == 1 and rejected[0]["reason"] == "claim_not_in_source"


def test_claim_unknown_field_rejected(main_report):
    fi, ch = main_report
    facts, rejected = L.claims_to_facts(ch, [{"field": "favourite_colour", "value_raw": "Design"}], fi)
    assert facts == [] and rejected[0]["reason"] == "field_not_allowed"


def test_claim_in_source_kept(main_report):
    fi, ch = main_report
    import re
    num = re.search(r"\b\d{2,3}\b", ch.text).group(0)
    facts, rejected = L.claims_to_facts(ch, [{"field": "design_speed_kmph", "value_raw": num, "unit": "km/h"}], fi)
    assert len(facts) == 1 and not rejected
    f = facts[0]
    b, cb = f.sources[0].bbox, ch.bbox
    assert cb[0] - 1 <= b[0] and b[2] <= cb[2] + 1 and cb[1] - 1 <= b[1] and b[3] <= cb[3] + 1
    assert f.method.value == "llm_claim" and f.record_type == "design_param"


def test_ocr_double_read(sample):
    fi = inspect(find(sample, "*Pavement Design Report.pdf"))
    same = L.ocr_scanned_page(fi, 7, FakeLLM(ocr_texts=["Table 3: CBR 8%", "Table 3: CBR 8%"]))
    assert same.method.value == "vision" and same.verification.value == "verified"
    diff = L.ocr_scanned_page(fi, 7, FakeLLM(ocr_texts=["Table 3: CBR 8%", "Table 3: CBR 6%"]))
    assert diff.verification.value == "needs_check"


def test_claim_digits_inside_a_longer_number_rejected(main_report):
    import re
    fi, ch = main_report
    longer = next(m.group(0) for m in re.finditer(r"\b\d{3,}\b", ch.text))
    part = longer[:-1]  # e.g. '10' inside '100'
    if re.search(rf"(?<![\w.+]){re.escape(part)}(?![\w.+])", ch.text):
        pytest.skip("the shorter number also appears on its own in this chunk")
    facts, rejected = L.claims_to_facts(ch, [{"field": "design_speed_kmph", "value_raw": part}], fi)
    assert facts == [] and rejected[0]["reason"] == "claim_not_in_source"
