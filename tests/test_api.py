from collections import Counter

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from src import app as api
from src import arxiv_client, config, parsing, storage, visitors
from src.arxiv_client import ArxivPaper
from src.models.errors import ModelUnavailable
from src.models.summarizer import RemoteSummarizer, Summarizer

SAMPLES = "tests/samples"


class EchoSummarizer(Summarizer):
    name = "echo"

    def t5_generate(self, prompt, max_len=150):
        return "A short result."


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(api, "get_summarizer", EchoSummarizer)
    return TestClient(api.app)


def upload(client, name, data, url="/summarize"):
    return client.post(url, files={"file": (name, data)})


def sample(name):
    with open(f"{SAMPLES}/{name}", "rb") as f:
        return f.read()


def test_pdf(client):
    res = upload(client, "averages.PDF", sample("averages.pdf"))
    assert res.status_code == 200
    body = res.json()
    assert body["source_type"] == "pdf"
    assert body["abstract_summary"] == "A short result."
    assert len(body["sections"]) == 5


@pytest.mark.parametrize("url", ["/summarize", "/summarize-latex"])
def test_latex(client, url):
    res = upload(client, "squares.tex", sample("squares.tex"), url)
    assert res.status_code == 200
    body = res.json()
    assert body["title"] == "Sums and differences of square numbers"
    assert body["important_equations"][0]["latex"]


def test_rejects_bad_uploads(client, monkeypatch):
    assert upload(client, "notes.docx", b"x").status_code == 415
    assert upload(client, "bad.pdf", b"not a pdf").status_code == 422
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 0)
    assert upload(client, "big.tex", b"x").status_code == 413


@pytest.fixture
def visits(monkeypatch):
    monkeypatch.setattr(visitors, "_used", Counter())
    monkeypatch.setattr(config, "VISITOR_LIMIT", 1)


def test_failed_papers_do_not_use_the_visitor_limit(client, visits, monkeypatch):
    for _ in range(2):
        assert upload(client, "bad.pdf", b"not a pdf").status_code == 422

    paper = sample("squares.tex")
    with monkeypatch.context() as m:
        m.setattr(config, "DAILY_LIMIT", 0)
        assert "limit for new papers" in upload(client, "squares.tex", paper).json()["detail"]

    assert upload(client, "squares.tex", paper).status_code == 200
    assert "You have reached" in upload(client, "bad.pdf", b"not a pdf").json()["detail"]


def test_one_visitor_cannot_use_up_the_daily_limit(client, visits, monkeypatch):
    def busy(self, paper):
        raise ModelUnavailable("busy")

    monkeypatch.setattr(config, "DAILY_LIMIT", 2)
    monkeypatch.setattr(EchoSummarizer, "summarize", busy)
    paper = sample("squares.tex")
    assert upload(client, "squares.tex", paper).status_code == 503
    for _ in range(3):
        assert "You have reached" in upload(client, "squares.tex", paper).json()["detail"]
    assert storage.take_daily_slot(2)  # the other visitors still have one


def test_a_paper_that_takes_too_long_counts(client, visits, monkeypatch):
    def slow(*args):
        raise parsing.TooSlow("This paper takes too long to read.")

    monkeypatch.setattr(parsing, "read_file", slow)
    assert upload(client, "slow.pdf", b"x").status_code == 422
    assert upload(client, "slow.pdf", b"x").status_code == 429


def test_missing_model_is_reported(client, monkeypatch):
    def unavailable():
        raise ModelUnavailable("No model is configured")

    monkeypatch.setattr(api, "get_summarizer", unavailable)
    res = upload(client, "squares.tex", sample("squares.tex"))
    assert res.status_code == 503
    assert "No model" in res.json()["detail"]


def test_remote_model_failure():
    with pytest.raises(ModelUnavailable):
        RemoteSummarizer("http://127.0.0.1:9", timeout=1).t5_generate("hi")


def test_metrics_and_feedback(client):
    assert client.post("/feedback", json={"rating": 5}).status_code == 200
    assert client.post("/feedback", json={"rating": 9}).status_code == 422
    for field, limit in (("name", config.MAX_NAME), ("comments", config.MAX_COMMENTS)):
        assert client.post("/feedback", json={"rating": 5, field: "a" * limit}).status_code == 200
        too_long = client.post("/feedback", json={"rating": 5, field: "a" * (limit + 1)})
        assert too_long.status_code == 422
    client.get("/no-such-page")
    text = client.get("/metrics").text
    assert "summariq_request_count_total{" in text
    assert "/no-such-page" not in text


def test_crashes_are_counted(client, monkeypatch):
    def crash(*args):
        raise RuntimeError

    monkeypatch.setattr(api.storage, "save_feedback", crash)
    labels = {"method": "POST", "endpoint": "/feedback", "http_status": "500"}
    before = REGISTRY.get_sample_value("summariq_request_count_total", labels) or 0
    client = TestClient(api.app, raise_server_exceptions=False)
    assert client.post("/feedback", json={"rating": 5}).status_code == 500
    assert REGISTRY.get_sample_value("summariq_request_count_total", labels) == before + 1


@pytest.fixture
def arxiv(monkeypatch):
    meta = ArxivPaper("2510.00001v1", "API title", ["A One"], "Abs")
    monkeypatch.setattr(arxiv_client, "fetch_metadata", lambda i: meta)
    monkeypatch.setattr(
        arxiv_client, "fetch_source", lambda i: {"main.tex": sample("squares.tex").decode()}
    )
    monkeypatch.setattr(arxiv_client, "fetch_pdf", lambda i: sample("averages.pdf"))


def test_arxiv_source(client, arxiv):
    body = client.post("/summarize-arxiv", json={"paper": "2510.00001"}).json()
    assert body["title"] == "API title"
    assert body["source_type"] == "tex"
    assert body["source_url"] == "https://arxiv.org/abs/2510.00001v1"


@pytest.mark.parametrize("source", [None, {"a.tex": "no main file"}])
def test_arxiv_falls_back_to_pdf(client, arxiv, monkeypatch, source):
    monkeypatch.setattr(arxiv_client, "fetch_source", lambda i: source)
    body = client.post("/summarize-arxiv", json={"paper": "2510.00001"}).json()
    assert body["source_type"] == "pdf"


@pytest.mark.parametrize("text", [
    b"", b"   \n", b"% only a comment\n",
    b"\\documentclass{article}\\begin{document}\\maketitle\\end{document}",
])
def test_empty_files_are_refused(client, monkeypatch, text):
    monkeypatch.setattr(config, "DAILY_LIMIT", 1)
    for _ in range(2):  # not saved, and not counted for the day
        answer = upload(client, "empty.tex", text)
        assert answer.status_code == 422 and "No readable text" in answer.json()["detail"]
    assert upload(client, "squares.tex", sample("squares.tex")).status_code == 200


def test_bad_arxiv_link(client):
    assert client.post("/summarize-arxiv", json={"paper": "hello"}).status_code == 422


def test_cached_papers_do_not_use_the_daily_limit(client, monkeypatch):
    monkeypatch.setattr(config, "DAILY_LIMIT", 1)
    first = upload(client, "squares.tex", sample("squares.tex"))
    assert first.status_code == 200
    assert upload(client, "averages.pdf", sample("averages.pdf")).status_code == 429
    assert upload(client, "squares.tex", sample("squares.tex")).json() == first.json()
