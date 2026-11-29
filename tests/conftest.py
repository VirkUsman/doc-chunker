"""Real Postgres with pgvector. Locally a pgvector container on a random host port is started
and removed afterwards. In CI the service container is used via TEST_DATABASE_URL."""

import os
import subprocess
import time
import uuid

import psycopg
import pytest
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def _docker(*args):
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture(scope="session")
def db_url():
    if os.environ.get("TEST_DATABASE_URL"):
        yield os.environ["TEST_DATABASE_URL"]
        return
    name = f"dc-test-{uuid.uuid4().hex[:8]}"
    try:
        _docker(
            "run",
            "-d",
            "--name",
            name,
            "-e",
            "POSTGRES_USER=dc",
            "-e",
            "POSTGRES_PASSWORD=dc",
            "-e",
            "POSTGRES_DB=dc",
            "-p",
            "127.0.0.1::5432",
            "pgvector/pgvector:pg16",
        )
        port = int(_docker("port", name, "5432").splitlines()[0].rsplit(":", 1)[1])
        url = f"postgresql://dc:dc@127.0.0.1:{port}/dc"
        for _ in range(80):
            try:
                with psycopg.connect(url, connect_timeout=2) as c:
                    c.execute("SELECT 1")
                    break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("postgres did not start")
        time.sleep(1)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


@pytest.fixture()
def store(db_url):
    from doc_chunker.store import Store, init_schema

    init_schema(db_url)
    pool = ConnectionPool(
        db_url, min_size=1, max_size=4, kwargs={"row_factory": dict_row}, open=True
    )
    s = Store(pool)
    s.clear()
    yield s
    pool.close()
