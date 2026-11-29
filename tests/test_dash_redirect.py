import pytest
from dpr_ingest.web.app import safe_next


@pytest.mark.parametrize("bad", ["//evil.com", "/\\evil.com", "\\\\evil.com", "https://evil.com", "javascript:alert(1)",
                                 "/ok\r\nSet-Cookie: x=1", "", "evil.com"])
def test_rejects_external_or_odd_targets(bad):
    assert safe_next(bad) == "/"


@pytest.mark.parametrize("good", ["/", "/findings", "/findings?severity=Critical&status=open", "/rules/GEO-R-ABS"])
def test_keeps_internal_paths(good):
    assert safe_next(good) == good
