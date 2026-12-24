from collections import Counter
from types import SimpleNamespace

import gradio as gr
import pytest
from fastapi.testclient import TestClient

from deployment import gradio_app
from deployment.gradio_app import render_diff
from src import app as api
from src import arxiv_client, config, examples, parsing, storage, visitors
from src.equation_diff import diff, update_rule, why_unread
from tests.test_equation_diff import ADAM, ADAMW


def paper(text, title):
    passage = {"id": 1, "display": text, "section_name": "Method <b>", "page": 3}
    return {"title": title, "source_type": "tex", "passages": [passage]}


PAPERS = {
    "1412.6980": paper(ADAM, "Adam <script>"), "1711.05101": paper(ADAMW, "AdamW"),
    "1706.03762": paper("No optimizer here.", "Attention"),
}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    api._metadata.cache_clear()
    monkeypatch.setattr(visitors, "_used", Counter())
    monkeypatch.setattr(examples, "_saved", dict)
    reads = []

    def read(meta):
        reads.append(meta.id)
        return PAPERS[meta.id]

    monkeypatch.setattr(
        arxiv_client, "fetch_metadata",
        lambda i: arxiv_client.ArxivPaper(i, PAPERS[i]["title"], [], ""),
    )
    monkeypatch.setattr(parsing, "read_arxiv", read)
    monkeypatch.setattr(parsing, "run", lambda function, *args, timeout: function(*args))
    client = TestClient(api.app)
    client.reads = reads
    return client


def compare(client, first, second):
    return client.post("/compare-arxiv", json={"first": first, "second": second})


def test_compare(client):
    answer = compare(client, "1412.6980", "https://arxiv.org/abs/1711.05101")
    assert answer.status_code == 200
    found = answer.json()
    changed, = (s for s in found["steps"] if s["status"] == "changed")
    assert changed["second"]["marked"].endswith(r"\textcolor{#2da44e}{- \eta \lambda \theta}")
    assert changed["second"]["page"] == 3
    assert found["check"]["settings"] == {"\\eta": 1, "\\lambda": 0}
    # The second time, nothing is read again.
    assert compare(client, "1412.6980", "1711.05101").json() == found
    assert client.reads == ["1412.6980", "1711.05101"]


@pytest.mark.parametrize("first, second, message", [
    ("hello", "1412.6980", "arXiv link"),
    ("1412.6980", "arxiv.org/abs/1412.6980", "two different"),
    ("1412.6980", "arxiv.org/abs/1412.6980v9", "two different"),
    ("1412.6980v1", "1412.6980v9", "two different"),
    ("1412.6980", "1706.03762", "“Attention” cannot be compared"),
])
def test_what_cannot_be_compared(client, first, second, message):
    answer = compare(client, first, second)
    assert answer.status_code == 422 and message in answer.json()["detail"]


def page(first, second):
    found = diff(first, second)
    found["papers"] = [
        {"title": p["title"], "url": "https://arxiv.org/abs/1", "source_type": "tex"}
        for p in (first, second)
    ]
    return render_diff(found)


def test_page():
    text = page(PAPERS["1412.6980"], PAPERS["1711.05101"])
    assert "same results when $\\eta = 1$ and $\\lambda = 0$" in text
    assert "**New term:** $- \\eta \\lambda \\theta$" in text
    assert "<script" not in text and "Method <b>" not in text
    # Everything opens and closes on one line, so Markdown leaves it alone.
    for line in text.split("\n"):
        assert line.count("<details>") == line.count("</details>")
        assert line.count("$") % 2 == 0


def test_page_says_what_is_not_proven():
    start = r"learning rate $\alpha$ $g_t = \nabla f(\theta_{t-1})$ "
    unclear = paper(start + r"$\theta_t = \theta_{t-1} - \alpha g_t / \kappa$", "A")
    text = page(unclear, unclear)
    assert "Nothing proves that these mean the same in both papers: $\\kappa$." in text
    assert "only if $\\kappa$ means the same in both papers, which nothing proves" in text


def test_formulas_cannot_break_out():
    from deployment.gradio_app import formula

    assert formula("a $ <img src=x>\n\n b") == r"$a  \lt img src=x\gt b$"


def test_refusals_are_remembered(client):
    first = compare(client, "1412.6980", "1706.03762")
    assert "No equation for the gradient" in first.json()["detail"]
    assert compare(client, "1412.6980", "1706.03762").json() == first.json()
    assert client.reads == ["1412.6980", "1706.03762"]


def test_daily_limit_counts_only_new_comparisons(client, monkeypatch):
    monkeypatch.setattr(config, "COMPARE_LIMIT", 1)
    monkeypatch.setattr(config, "DAILY_LIMIT", 1)
    assert compare(client, "1412.6980", "1711.05101").status_code == 200
    assert compare(client, "1412.6980", "1711.05101").status_code == 200
    answer = compare(client, "1711.05101", "1412.6980")
    assert answer.status_code == 429 and "Today's limit" in answer.json()["detail"]
    assert len(client.reads) == 2
    assert storage.take_daily_slot(1)  # summaries are counted on their own


def test_failed_comparisons_do_not_use_the_visitor_limit(client, monkeypatch):
    monkeypatch.setattr(config, "VISITOR_LIMIT", 1)

    def fail(meta):
        raise arxiv_client.ArxivError("arXiv is not responding.")

    with monkeypatch.context() as m:
        m.setattr(parsing, "read_arxiv", fail)
        assert compare(client, "1412.6980", "1711.05101").status_code == 422
    with monkeypatch.context() as m:
        m.setattr(config, "COMPARE_LIMIT", 0)
        assert "new comparisons" in compare(client, "1412.6980", "1711.05101").json()["detail"]
    assert compare(client, "1412.6980", "1706.03762").status_code == 422  # refused: a result
    assert compare(client, "1412.6980", "1711.05101").status_code == 429


GRADIENT = r"$g_t = \nabla f(\theta_{t-1})$ "
UPDATE = r"$\theta_t = \theta_{t-1} - \alpha g_t$ "


@pytest.mark.parametrize("text, reason", [
    ("Only words.", "No equation for the gradient"),
    (GRADIENT + "Then the parameters are updated.", "no equation after it"),
    ("SGD [citation] is " + GRADIENT + UPDATE, "cited from other papers"),
    (GRADIENT + UPDATE + GRADIENT + r"$\theta_t = \theta_{t-1} - \eta g_t^2$", "several algorithms"),
])
def test_refusal_says_why(text, reason):
    unread = paper(text, "New <b>")
    assert update_rule(unread) is None
    assert reason in why_unread(unread)


def test_refusal_is_shown_on_the_page(monkeypatch):
    def refuse(*args, **kwargs):
        raise gr.Error("“A <b>” cannot be compared.\n\n“B” cannot be compared.")

    monkeypatch.setattr(gradio_app, "post", refuse)
    assert gradio_app.compare("1", "2") == (
        "### No comparison\n\n“A &lt;b&gt;” cannot be compared.\n\n“B” cannot be compared."
    )


def test_limit_of_one_visitor(client, monkeypatch):
    monkeypatch.setattr(config, "VISITOR_LIMIT", 1)

    def go(first, second, visitor):
        return client.post(
            "/compare-arxiv", json={"first": first, "second": second},
            headers={visitors.HEADER: visitor},
        ).status_code

    assert go("1412.6980", "1711.05101", "2001:db8:1:2::1") == 200
    assert go("1412.6980", "1711.05101", "2001:db8:1:2::1") == 200  # saved
    assert go("1711.05101", "1412.6980", "2001:db8:1:2:ffff::9") == 429  # the same home
    assert go("1711.05101", "1412.6980", "192.0.2.7") == 200


@pytest.mark.parametrize("forwarded, proxies, found", [
    ("6.6.6.6, 192.0.2.7", 1, "192.0.2.7"),  # the first one is made up
    ("6.6.6.6, 192.0.2.7, 10.0.0.1", 2, "192.0.2.7"),
    ("6.6.6.6", 0, "10.0.0.9"),
    (None, 1, "10.0.0.9"),
    ("192.0.2.7", 2, "10.0.0.9"),
])
def test_address_behind_proxies(forwarded, proxies, found):
    assert visitors.address("10.0.0.9", forwarded, proxies) == found


def test_page_says_who_asks(monkeypatch):
    sent = {}

    def post(url, headers, **kwargs):
        sent.update(headers)
        raise gradio_app.requests.ConnectionError

    monkeypatch.setattr(gradio_app.requests, "post", post)
    monkeypatch.setattr(gradio_app, "PROXIES", 1)
    request = SimpleNamespace(
        client=SimpleNamespace(host="10.0.0.9"), headers={"x-forwarded-for": "192.0.2.7"}
    )
    assert "not reachable" in gradio_app.compare("1", "2", request)
    assert sent == {visitors.HEADER: "192.0.2.7"}


def test_examples_by_version():
    saved = examples.find("1412.6980", "1711.05101", api.COMPARE_VERSION)
    adam, adamw = (paper["url"].rsplit("/", 1)[-1] for paper in saved["papers"])
    assert examples.find(adam, "1711.05101", api.COMPARE_VERSION) == saved
    assert examples.find(adam, adamw, api.COMPARE_VERSION) == saved
    assert examples.find("1412.6980v1", "1711.05101", api.COMPARE_VERSION) is None


@pytest.mark.parametrize("pair", gradio_app.EXAMPLES)
def test_examples_are_shipped(pair):
    """If this fails after a new COMPARE_VERSION, run python -m src.examples."""
    found = examples.find(*(gradio_app.CHECKED[name] for name in pair), api.COMPARE_VERSION)
    assert "Checked with numbers" in render_diff(found) or "Not checked" in render_diff(found)


def test_examples_need_neither_arxiv_nor_a_slot(client, monkeypatch):
    saved = {"papers": [
        {"url": f"https://arxiv.org/abs/{i}"} for i in ("1412.6980v9", "1711.05101v3")
    ]}
    monkeypatch.setattr(examples, "_saved", lambda: {
        "version": api.COMPARE_VERSION, "results": {"1412.6980|1711.05101": saved},
    })
    monkeypatch.setattr(config, "VISITOR_LIMIT", 0)
    assert compare(client, "1412.6980", "arxiv.org/abs/1711.05101").json() == saved
    assert compare(client, "1711.05101", "1412.6980").status_code == 429
