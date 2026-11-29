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


@pytest.fixture(scope="session")
def package_db(sample, tmp_path_factory) -> Path:
    """A fresh part 1 package DB for the sample (parse cache in out/ is reused, so this is ~1 minute)."""
    from dpr_ingest.pipeline import run
    db = tmp_path_factory.mktemp("pkg") / "nh753b.db"
    run(sample, db, out_dir=Path(__file__).resolve().parent.parent / "out", use_llm=False)
    return db


@pytest.fixture
def app_with_project(package_db, tmp_path):
    from dpr_ingest.rules.appdb import AppDB
    from dpr_ingest.rules.model import load_catalogue
    app = AppDB(tmp_path / "app.db")
    app.seed_rules(load_catalogue())
    pid = app.add_project("NH-753B", package_db.parent, package_db)
    return app, pid


@pytest.fixture
def dash(app_with_project, tmp_path):
    """Dashboard client on a seeded project with one rule run, officer cookie set."""
    from fastapi.testclient import TestClient
    from dpr_ingest.rules.engine import run_rules
    from dpr_ingest.web.app import create_dashboard
    app, pid = app_with_project
    run_rules(app, pid, "test")
    c = TestClient(create_dashboard(app.path, tmp_path / "out"))
    c.cookies.set("officer", "S. Agrawal")
    return c, app, pid
