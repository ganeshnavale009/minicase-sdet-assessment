"""Fixtures shared by every MiniCase test.

The service under test is isolated: a fresh SQLite file and a free port. `scripts/run_checks.py`
starts one service for the whole run and passes MINICASE_URL / MINICASE_TEST_DB. When those are
not set (for example `pytest tests/api`), the session starts its own service.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from testkit.api import Api
from testkit.server import ROOT, Service
from testkit.storage import connect_read_only


@pytest.fixture(scope="session")
def service(tmp_path_factory):
    url, db = os.environ.get("MINICASE_URL"), os.environ.get("MINICASE_TEST_DB")
    if url and db:
        yield {"url": url, "db": Path(db)}
        return
    tmp = tmp_path_factory.mktemp("minicase")
    svc = Service(tmp / "minicase.db", ROOT / "reports" / "run" / "service-pytest.log").start()
    try:
        yield {"url": svc.url, "db": svc.db_path}
    finally:
        svc.stop()


@pytest.fixture(scope="session")
def base_url(service):
    """Used by pytest-playwright: page.goto("/") opens the isolated service."""
    return service["url"]


@pytest.fixture
def api(service) -> Api:
    return Api(service["url"])


@pytest.fixture
def db_ro(service):
    conn = connect_read_only(service["db"])
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture(scope="session")
def documents_dir() -> Path:
    return ROOT / "documents"


@pytest.fixture(scope="session")
def expected_dir() -> Path:
    return ROOT / "expected"
