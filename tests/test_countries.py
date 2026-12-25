import gzip

import pytest
from fastapi.testclient import TestClient

from src import app as api
from src import arxiv_client, config, countries, storage, visitors
from src.arxiv_client import ArxivPaper

INDIA, GERMANY = "49.36.0.1", "91.0.0.1"


@pytest.fixture
def free_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_FREE_PLAN", True)
    monkeypatch.setattr(config, "LLM_API_KEY", "key")
    monkeypatch.setattr(config, "CHOSEN_BACKEND", "")
    monkeypatch.setattr(config, "FEEDBACK_DB", "")
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))

    def no_model():
        raise AssertionError("the model must not be used")

    monkeypatch.setattr(api, "get_summarizer", no_model)


@pytest.fixture
def client():
    return TestClient(api.app)


def from_(address):
    return {"headers": {visitors.HEADER: address}}


@pytest.mark.parametrize("address, blocked", [
    (INDIA, False), ("8.8.8.8", False), ("2405:200::1", False), ("2600:1700::1", False),
    (GERMANY, True), ("::ffff:91.0.0.1", True), ("2003::1", True),  # Germany
    ("81.128.0.1", True), ("85.0.0.1", True), ("193.156.0.1", True),  # UK, Switzerland, Norway
    ("10.0.0.1", True), ("169.254.1.1", True), ("::1", True), ("", True), ("unknown", True),
])
def test_who_is_blocked(free_plan, address, blocked):
    assert countries.blocked(address) is blocked


def test_everyone_may_use_other_plans(monkeypatch):
    monkeypatch.setattr(config, "LLM_FREE_PLAN", False)
    assert not countries.blocked(GERMANY) and not countries.blocked("127.0.0.1")


def test_list_of_countries(free_plan, monkeypatch, tmp_path):
    with gzip.open(tmp_path / "list.csv.gz", "wt") as f:
        f.write(
            "1.0.0.0,1.0.0.255,AU\n1.0.1.0,1.0.1.255,FR\n1.0.2.0,1.0.2.255,GB\n1.0.3.0,1.0.3.255,US\n"
            "2a00::,2a00::ffff:ffff:ffff:ffff,US\n2a00:0:0:1::,2a00:0:0:1::ff,CH\n"
        )
    monkeypatch.setattr(countries, "DATA", tmp_path / "ranges.gz")
    countries.build(tmp_path / "list.csv.gz", countries.DATA)
    try:
        assert [len(starts) for starts, _ in countries._ranges().values()] == [1, 1]
        found = ["1.0.0.255", "1.0.1.0", "1.0.2.255", "1.0.3.0", "2a00::1", "2a00:0:0:1::1", "2a00:0:0:2::"]
        assert [countries.blocked(a) for a in found] == [False, True, True, False, False, True, False]
    finally:
        countries._ranges.cache_clear()


def test_what_the_page_is_told(free_plan, client):
    here = client.get("/settings", **from_(INDIA)).json()
    assert here["summarizer"] and not here["country_blocked"] and here["checks_country"]
    there = client.get("/settings", **from_(GERMANY)).json()
    assert not there["summarizer"] and there["country_blocked"] and there["checks_country"]


def test_model_is_refused_before_anything_is_read(free_plan, client, monkeypatch):
    monkeypatch.setattr(arxiv_client, "fetch_metadata", lambda i: pytest.fail("read"))
    pdf = ("a.pdf", b"%PDF-1.4")
    answers = [
        client.post("/summarize-arxiv", json={"paper": "1706.03762"}, **from_(GERMANY)),
        client.post("/summarize", files={"file": pdf}, **from_(GERMANY)),
        client.post("/summarize-latex", files={"file": pdf}, **from_(GERMANY)),
        client.post(
            "/compare-files", files={"first_file": pdf, "second_file": ("b.tex", b"x")},
            **from_(GERMANY),
        ),
    ]
    for answer in answers:
        assert answer.status_code == 403 and "your country" in answer.json()["detail"]


def test_saved_overview_is_refused_too(free_plan, client, monkeypatch):
    monkeypatch.setattr(api, "_metadata", lambda i, day: ArxivPaper(i, "T", [], ""))
    storage.save_summary(
        f"compare|{api.COMPARE_VERSION}|1706.03762|2106.09685", {"refused": "No update rule."}
    )
    answer = client.post(
        "/compare-arxiv", json={"first": "1706.03762", "second": "2106.09685"}, **from_(GERMANY)
    )
    assert answer.status_code == 403
    assert answer.json()["detail"].startswith("No update rule.\n\nShowing any two papers")


def test_optimizers_work_everywhere(free_plan, client):
    answer = client.post(
        "/compare-arxiv", json={"first": "1412.6980", "second": "1711.05101"}, **from_(GERMANY)
    )
    assert answer.status_code == 200 and answer.json()["steps"]
