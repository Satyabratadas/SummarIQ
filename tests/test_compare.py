from collections import Counter

import pytest
from fastapi.testclient import TestClient

from src import app as api
from src import arxiv_client, config, examples, parsing, storage, visitors
from src.equation_diff import diff, update_rule, why_unread
from src.models.errors import ModelUnavailable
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


def test_what_nothing_proves_is_named():
    start = r"learning rate $\alpha$ $g_t = \nabla f(\theta_{t-1})$ "
    unclear = paper(start + r"$\theta_t = \theta_{t-1} - \alpha g_t / \kappa$", "A")
    found = diff(unclear, unclear)
    assert found["check"]["assumed"] == ["\\kappa"]
    assert ["\\kappa"] in [step["unsure"] for step in found["steps"]]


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


def test_only_comparisons_that_take_a_shared_slot_use_the_visitor_limit(client, monkeypatch):
    monkeypatch.setattr(config, "VISITOR_LIMIT", 1)

    with monkeypatch.context() as m:
        m.setattr(config, "COMPARE_LIMIT", 0)
        for _ in range(2):
            assert "new comparisons" in compare(client, "1412.6980", "1711.05101").json()["detail"]

    def fail(meta):
        raise arxiv_client.ArxivError("arXiv is not responding.")

    monkeypatch.setattr(parsing, "read_arxiv", fail)
    assert compare(client, "1412.6980", "1711.05101").status_code == 422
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


def test_examples_by_version():
    saved = examples.find("1412.6980", "1711.05101", api.COMPARE_VERSION)
    adam, adamw = (paper["url"].rsplit("/", 1)[-1] for paper in saved["papers"])
    assert examples.find(adam, "1711.05101", api.COMPARE_VERSION) == saved
    assert examples.find(adam, adamw, api.COMPARE_VERSION) == saved
    assert examples.find("1412.6980v1", "1711.05101", api.COMPARE_VERSION) is None


@pytest.mark.parametrize("pair", examples.PAIRS)
def test_examples_are_shipped(pair):
    """If this fails after a new COMPARE_VERSION, run python -m src.examples."""
    assert examples.find(*pair, api.COMPARE_VERSION)["steps"]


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


class Summaries:
    """A language model that sums up any paper."""
    name = "fake"

    def __init__(self, fail=()):
        self.made, self.fail = [], set(fail)

    def summarize(self, paper):
        if paper["title"] in self.fail:
            raise ModelUnavailable("The model is busy right now.")
        self.made.append(paper["title"])
        return {"title": paper["title"], "authors": [], "tldr": f"About {paper['title']}."}


@pytest.fixture
def model(client, monkeypatch):
    model = Summaries()
    monkeypatch.setattr(config, "LLM_API_KEY", "x")
    monkeypatch.setattr(api, "get_summarizer", lambda: model)
    monkeypatch.setitem(PAPERS, "2106.09685", paper("Low rank.", "LoRA"))
    return model


def test_any_two_papers_are_shown_side_by_side(client, model):
    answer = compare(client, "1706.03762", "2106.09685")
    assert answer.status_code == 200
    found = answer.json()
    assert found["kind"] == "overview"
    assert "“Attention”" in found["reason"] and "“LoRA”" in found["reason"]
    assert [s["tldr"] for s in found["summaries"]] == ["About Attention.", "About LoRA."]
    assert [(p["title"], p["source_type"]) for p in found["papers"]] == [
        ("Attention", "tex"), ("LoRA", "tex"),
    ]
    # Saved, also for the pair the other way round, which only reads the equations again.
    assert compare(client, "1706.03762", "2106.09685").json() == found
    assert client.reads == ["1706.03762", "2106.09685"]
    turned = compare(client, "2106.09685", "1706.03762").json()
    assert turned["summaries"] == found["summaries"][::-1]
    assert sorted(model.made) == ["Attention", "LoRA"]


def test_two_optimizers_need_no_model(client, model):
    assert "kind" not in compare(client, "1412.6980", "1711.05101").json()
    assert model.made == []


def test_a_summary_and_a_comparison_share_their_work(client, model):
    client.post("/summarize-arxiv", json={"paper": "2106.09685"})
    assert compare(client, "1412.6980", "2106.09685").json()["kind"] == "overview"
    assert model.made == ["LoRA", "Adam <script>"]


def test_side_by_side_counts_each_new_paper_once(client, model, monkeypatch):
    monkeypatch.setattr(config, "VISITOR_LIMIT", 2)
    monkeypatch.setattr(config, "DAILY_LIMIT", 2)
    assert compare(client, "1706.03762", "2106.09685").status_code == 200
    assert not storage.take_daily_slot(2)
    assert not visitors.take_slot("testclient")
    assert compare(client, "1706.03762", "2106.09685").status_code == 200  # saved


@pytest.mark.parametrize("setting, message", [
    ("DAILY_LIMIT", "new papers is reached"), ("VISITOR_LIMIT", "You have reached"),
])
def test_side_by_side_keeps_to_the_limits(client, model, monkeypatch, setting, message):
    monkeypatch.setattr(config, setting, 1)
    answer = compare(client, "1706.03762", "2106.09685")
    assert answer.status_code == 429 and message in answer.json()["detail"]
    assert model.made == []


def test_a_busy_model_does_not_lose_the_other_summary(client, model):
    model.fail = {"LoRA"}
    answer = compare(client, "1706.03762", "2106.09685")
    assert answer.status_code == 503 and "busy" in answer.json()["detail"]
    model.fail = set()
    assert compare(client, "1706.03762", "2106.09685").status_code == 200
    assert model.made == ["Attention", "LoRA"]


def test_equations_that_take_too_long_do_not_stop_the_comparison(client, model, monkeypatch):
    def slow(function, *args, timeout):
        raise parsing.TooSlow("This paper takes too long to read.")

    monkeypatch.setattr(parsing, "run", slow)
    found = compare(client, "1412.6980", "1711.05101").json()
    assert found["kind"] == "overview" and "could not be compared" in found["reason"]
