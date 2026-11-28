from pathlib import Path
import pytest

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "extracted"


@pytest.fixture(scope="session")
def sample() -> Path:
    if not SAMPLE.exists():
        pytest.skip("sample data not present")
    return SAMPLE


def find(sample: Path, pattern: str) -> Path:
    hits = sorted(sample.rglob(pattern))
    assert hits, f"no sample file matches {pattern}"
    return hits[0]
