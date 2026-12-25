import os
import sqlite3
from datetime import UTC, datetime

import psycopg
import pytest
from fastapi.testclient import TestClient

from src import app as api
from src import config, storage

# A database that may be emptied, see tests/test_reviews.py
POSTGRES = os.getenv("TEST_POSTGRES", "")


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, monkeypatch, tmp_path):
    """Runs SQL on the database that is tested."""
    path = str(tmp_path / "test.db")
    monkeypatch.setattr(config, "DB_PATH", path)
    monkeypatch.setattr(storage, "_ready", set())
    if request.param == "sqlite":
        monkeypatch.setattr(config, "FEEDBACK_DB", "")
        connect = lambda: sqlite3.connect(path)  # noqa: E731
    else:
        if not POSTGRES:
            pytest.skip("TEST_POSTGRES is not set")
        monkeypatch.setattr(config, "FEEDBACK_DB", POSTGRES)
        connect = lambda: psycopg.connect(POSTGRES)  # noqa: E731
        with connect() as db:
            db.execute("DROP TABLE IF EXISTS summaries, usage")

    def run(sql):
        with connect() as db:
            return db.execute(sql)

    return run


def test_results_are_kept(store):
    assert storage.get_summary("a") is None
    result = {"tldr": "It's 100% \"ünï\" \x00 $\\nabla$", "list": [1, None]}
    storage.save_summary("a", result)
    storage.save_summary("b", {})
    assert storage.get_summary("a") == result
    storage.save_summary("a", {"new": True})
    assert storage.get_summary("a") == {"new": True}


def test_old_results_are_deleted(store):
    storage.save_summary("old", {"a": 1})
    store("UPDATE summaries SET created = '2020-01-01 00:00:00'")
    storage.save_summary("new", {"a": 2})
    assert storage.get_summary("old") is None and storage.get_summary("new") == {"a": 2}


def test_daily_limit(store):
    assert not storage.take_daily_slot(0)
    assert [storage.take_daily_slot(2) for _ in range(3)] == [True, True, False]
    assert storage.take_daily_slot(1, " compare")
    today = datetime.now(UTC).date().isoformat()
    store(f"UPDATE usage SET day = '2020-01-01' WHERE day = '{today}'")
    assert storage.take_daily_slot(2)


def test_database_that_does_not_answer(monkeypatch, caplog):
    monkeypatch.setattr(config, "FEEDBACK_DB", "postgresql://me:secret-word@127.0.0.1:1/x")
    storage.save_summary("a", {})  # the visitor still gets the result
    with pytest.raises(storage.Unavailable):
        storage.take_daily_slot(5)  # nothing new without a limit
    monkeypatch.setattr(api, "_metadata", lambda i, day: api.arxiv_client.ArxivPaper(i, "T", [], ""))
    answer = TestClient(api.app).post(
        "/compare-arxiv", json={"first": "1706.03762", "second": "2106.09685"}
    )
    assert answer.status_code == 503 and "database" in answer.json()["detail"]
    assert "secret-word" not in answer.text + caplog.text
