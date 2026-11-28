import pytest
from pydantic import ValidationError
from dpr_ingest.models import Fact, Source, DocType, Method


def _src():
    return Source(file_id="abc", file_name="Schedule B.pdf", doc_type=DocType.schedule_b,
                  page=11, bbox=(84.7, 285.8, 127.5, 299.0), text_snippet="130+250")


def test_fact_requires_source():
    with pytest.raises(ValidationError):
        Fact(record_type="structure", record_key="k", field="ch_km", value_raw="130+250",
             value_norm=130.25, unit="km", sources=[], method=Method.table_parse, extractor_ver="t")


def test_fact_roundtrip_json():
    f = Fact(record_type="structure", record_key="schedule_b:VUP@130+250", field="ch_km",
             value_raw="130+250", value_norm=130.25, unit="km", sources=[_src()],
             method=Method.table_parse, extractor_ver="t")
    assert Fact.model_validate_json(f.model_dump_json()) == f
