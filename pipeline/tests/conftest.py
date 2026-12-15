import os

import psycopg
import pytest


@pytest.fixture
def db():
    """A connection whose changes are always rolled back. Skips if PostGIS is unavailable."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    try:
        conn = psycopg.connect(url, connect_timeout=2)
    except psycopg.OperationalError:
        pytest.skip("PostGIS not reachable (run `make db-up`)")
    yield conn
    conn.rollback()
    conn.close()


@pytest.fixture
def ref_db(db):
    """Like `db`, but also needs the reference geography."""
    if db.execute("SELECT to_regclass('ref.ne_admin0_lines')").fetchone()[0] is None:
        pytest.skip("Schema missing (run `make reference`)")
    if not db.execute("SELECT EXISTS (SELECT FROM ref.ne_admin0_lines)").fetchone()[0]:
        pytest.skip("Reference geography not loaded (run `make reference`)")
    return db


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """On GitHub everything is set up, so a skipped test means something broke."""
    report = yield
    if report.skipped and os.environ.get("CI"):
        report.outcome = "failed"
        report.longrepr = f"skipped in CI: {report.longrepr}"
    return report
