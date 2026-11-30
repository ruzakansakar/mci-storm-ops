"""Tests run on their own database. pytest wipes and rebuilds it, so it must never be the demo database: before anything
imports the app's settings, DATABASE_URL is pointed at TEST_DATABASE_URL from .env, and the run stops if that is missing or
names the same database as DATABASE_URL."""
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from dotenv import dotenv_values


def _same_database(a, b):
    """Two connection strings name the same database: same host (Neon's pooled and direct hosts are one), port and name."""
    def key(url):
        u = urlsplit(url.strip())
        host = (u.hostname or "").lower().replace("-pooler.", ".")
        return host, u.port or 5432, u.path.lstrip("/")
    return a.strip() == b.strip() or key(a) == key(b)


def _use_test_database():
    env = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    test_url = (os.environ.get("TEST_DATABASE_URL") or env.get("TEST_DATABASE_URL") or "").strip()
    demo_urls = [u for u in (env.get("DATABASE_URL"), os.environ.get("DATABASE_URL")) if u]
    if not test_url or "USER:PASSWORD" in test_url:
        pytest.exit("TEST_DATABASE_URL is not set in .env. The tests wipe their database, so they need their own: create a "
                    "second Neon database (or branch) and paste its connection string after TEST_DATABASE_URL=.", returncode=4)
    if any(_same_database(test_url, u) for u in demo_urls):
        pytest.exit("TEST_DATABASE_URL names the same database as DATABASE_URL. The tests would wipe the demo database, so "
                    "they will not run: point TEST_DATABASE_URL at a separate database.", returncode=4)
    os.environ["DATABASE_URL"] = test_url          # set before backend.settings loads .env (which never overrides it)


_use_test_database()

from backend.database import connect  # noqa: E402  (only after the test database is chosen)
from scripts.reset_db import main as reset  # noqa: E402


class _Connection:
    """One database connection for the whole run. The cloud database closes a connection that sits idle for a long time (the
    long in-memory simulations run between database tests), so each test checks it first and reconnects if it was closed."""

    def __init__(self):
        self.conn = None

    def cursor(self):
        if self.conn is not None:
            try:
                with self.conn.cursor() as cur:
                    cur.execute("SELECT 1")
            except Exception:
                try:
                    self.conn.close()
                except Exception:
                    pass
                self.conn = None
        if self.conn is None:
            self.conn = connect()
            self.conn.autocommit = True      # no transaction left open, so later tests can rebuild the database
        return self.conn.cursor()


@pytest.fixture(scope="session")
def _database():
    """Rebuild the database once per run."""
    reset()
    holder = _Connection()
    yield holder
    if holder.conn is not None:
        holder.conn.close()


@pytest.fixture
def db(_database):
    """Hand every test a cursor on a live connection."""
    with _database.cursor() as cur:
        yield cur


def one(cur, sql, *args):
    cur.execute(sql, args)
    return cur.fetchone()[0]
