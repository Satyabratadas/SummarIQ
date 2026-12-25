import os
import sqlite3
from collections import Counter

import psycopg
import pytest
from fastapi.testclient import TestClient

from src import app as api
from src import config, reviews, visitors

# A database that may be emptied, such as postgresql://postgres:test@localhost/postgres
POSTGRES = os.getenv("TEST_POSTGRES", "")


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(visitors, "_used", Counter())
    if request.param == "postgres":
        if not POSTGRES:
            pytest.skip("TEST_POSTGRES is not set")
        with psycopg.connect(POSTGRES) as db:
            db.execute("DROP TABLE IF EXISTS feedback")
    monkeypatch.setattr(config, "FEEDBACK_DB", POSTGRES if request.param == "postgres" else "")


@pytest.fixture
def client():
    return TestClient(api.app)


def send(client, visitor="192.0.2.1", **review):
    return client.post("/feedback", json=review, headers={visitors.HEADER: visitor})


def test_reviews_are_kept_with_their_paper(store, client):
    assert reviews.newest() == (0, None, [])
    quote = "It's \"wrong\"; DROP TABLE feedback; -- 100% ünïcode"
    assert send(client, rating=2, comments=quote, name="Ravi", paper="2106.09685").status_code == 200
    assert send(client, rating=5, comments="", paper="1412.6980,1711.05101").status_code == 200
    assert send(client, rating=5).status_code == 200
    count, average, found = reviews.newest()
    assert (count, float(average)) == (3, 4.0)
    assert [row[1:] for row in found] == [
        (5, None, None, None, None),
        (5, None, None, "1412.6980,1711.05101", api.COMPARE_VERSION),
        (2, quote, "Ravi", "2106.09685", api.PIPELINE_VERSION),
    ]
    assert all(row[0] for row in found)
    assert len(reviews.newest(limit=1)[2]) == 1


@pytest.mark.parametrize("paper", ["upload", "math.GT/0309136v2", "1412.6980"])
def test_papers_that_are_accepted(store, client, paper):
    assert send(client, rating=3, paper=paper).status_code == 200


@pytest.mark.parametrize("paper", ["", "my secret file.pdf", "1,2,3", "<b>", "1" * 101])
def test_other_text_is_not_a_paper(client, paper):
    assert send(client, rating=3, paper=paper).status_code == 422


def test_one_visitor_cannot_send_many(store, client, monkeypatch):
    monkeypatch.setattr(config, "FEEDBACK_LIMIT", 2)
    monkeypatch.setattr(config, "VISITOR_LIMIT", 0)  # papers are counted on their own
    assert [send(client, rating=1).status_code for _ in range(3)] == [200, 200, 429]
    assert send(client, visitor="192.0.2.2", rating=1).status_code == 200


def test_database_that_does_not_answer(client, monkeypatch, caplog):
    monkeypatch.setattr(visitors, "_used", Counter())
    monkeypatch.setattr(config, "FEEDBACK_LIMIT", 1)
    monkeypatch.setattr(config, "FEEDBACK_DB", "postgresql://me:secret-word@127.0.0.1:1/x")
    for _ in range(2):  # a review that was not saved does not count
        answer = send(client, rating=4, comments="Good")
        assert answer.status_code == 503
        assert "could not be saved" in answer.json()["detail"]
    assert "secret-word" not in answer.text + caplog.text


def test_database_from_before_papers_were_saved(monkeypatch, tmp_path):
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE feedback (id INTEGER PRIMARY KEY, name TEXT, rating INTEGER NOT NULL, "
            "comments TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        db.execute("INSERT INTO feedback (rating, comments) VALUES (4, 'old')")
    monkeypatch.setattr(config, "DB_PATH", path)
    monkeypatch.setattr(config, "FEEDBACK_DB", "")
    reviews.save(rating=5, comments="new", name=None, paper="upload", version="1")
    assert [(row[2], row[4]) for row in reviews.newest()[2]] == [("new", "upload"), ("old", None)]


def test_printed_reviews(store, client, capsys):
    send(client, rating=2, comments="First\nsecond \x1b[2J", name="Ana\x07", paper="2106.09685")
    reviews.main()
    text = capsys.readouterr().out
    assert "1 reviews in" in text and "2.0 of 5" in text
    assert "2/5  Ana\n" in text and "about 2106.09685" in text
    assert "  First\n  second [2J" in text
