import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src import app as api
from src import config, parsing, pdf_equations
from src.models import llm_summarizer
from src.models.llm_summarizer import LlmSummarizer
from src.pdf_equations import Pages, add_to, usable

SAMPLES = "tests/samples"


def sample(name):
    with open(f"{SAMPLES}/{name}", "rb") as f:
        return f.read()


def algorithm(last, name):
    return {"page": 1, "name": name, "steps": [
        r"g_t \leftarrow \nabla_\theta f_t(\theta_{t-1})",
        r"m_t \leftarrow \beta m_{t-1} + (1 - \beta) g_t",
        last,
    ]}


PLAIN = algorithm(r"\theta_t \leftarrow \theta_{t-1} - \alpha m_t", "Algorithm 1: Momentum")
ROOT = algorithm(r"\theta_t \leftarrow \theta_{t-1} - \alpha m_t / \sqrt{t}", "Algorithm 1: Decayed")


class Model(LlmSummarizer):
    """A model that answers from a list, one answer for each request."""

    def __init__(self, *answers):
        super().__init__("http://x", "key", "model")
        self.answers, self.asked = list(answers), []

    def _chat(self, messages):
        self.asked.append(messages)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)


@pytest.mark.parametrize("written, shown", [
    (r"$$a = b \label{eq:1}$$", "a = b"),
    (r"\[ x^{2} \tag{3} \]", "x^{2}"),
    (r"S = \{x\}", r"S = \{x\}"),
    ("a = b}", ""), ("a = {b", ""), ("a $ b", ""), ("x" * 601, ""), ("  ", ""),
])
def test_only_formulas_that_can_be_shown_are_kept(written, shown):
    assert usable(written) == shown


def test_found_math_is_added_to_the_paper():
    paper = {"passages": [
        {"id": 1, "page": 1, "section_name": "Intro", "display": "text"},
        {"id": 2, "page": 1, "section_name": "Method", "display": "See Algorithm 1 below."},
    ]}
    add_to(paper, Pages(
        equations=[{"page": 2, "latex": "a = b"}, {"page": 3, "number": "(1)", "latex": "c = d"}],
        algorithms=[PLAIN, {"page": 9, "steps": ["a = b", "c = d"]}],
    ))
    # Numbered equations come first, and each keeps its own place.
    assert paper["equations"] == ["c = d", "a = b"]
    assert paper["equation_places"][0] == {"page": 3, "number": "(1)"}
    # The algorithm of a page that does not exist is left out.
    [steps] = paper["update_passages"]
    assert steps["section_name"] == "Method" and steps["display"].startswith("$g_t")
    assert steps["display"].endswith("Algorithm 1: Momentum")


def test_the_model_gets_an_image_of_each_page():
    model = Model({"equations": [{"page": 1, "number": "(1)", "latex": "a = b"}]})
    images = pdf_equations.render(f"{SAMPLES}/squares.pdf")
    assert model.read_pages(images).equations[0].latex == "a = b"
    content = model.asked[0][0]["content"]
    assert [c["type"] for c in content].count("image_url") == len(images)
    assert content[2]["image_url"]["url"].startswith("data:image/png;base64,iVBOR")


def test_large_pages_are_sent_smaller_and_not_without_end(monkeypatch):
    monkeypatch.setattr(pdf_equations, "BIG_PAGE", 0)
    [first, *rest] = pdf_equations.render(f"{SAMPLES}/averages.pdf")
    assert first.startswith(b"\xff\xd8")  # JPEG
    model = Model({})
    model.read_pages([first])
    assert model.asked[0][0]["content"][2]["image_url"]["url"].startswith("data:image/jpeg")
    monkeypatch.setattr(pdf_equations, "MAX_BYTES", len(first))
    assert pdf_equations.render(f"{SAMPLES}/averages.pdf") == [first]


@pytest.mark.parametrize("answer, status", [
    ({"equations": []}, "read"),
    ("no JSON", "failed"),
    (llm_summarizer.ModelUnavailable("busy"), "failed"),
    (llm_summarizer.ModelUnavailable("no images", rejected=True), "unsupported"),
])
def test_a_paper_is_still_summarized_without_its_equations(answer, status):
    paper = parsing.read_file(sample("squares.pdf"), ".pdf", "squares.pdf")
    result = Model(answer, {"tldr": "Short."}).summarize(paper)
    assert result["tldr"] and result["page_equations"] == status
    assert result["important_equations"] == []


def test_the_summary_says_where_an_equation_is():
    paper = parsing.read_file(sample("squares.pdf"), ".pdf", "squares.pdf")
    model = Model(
        {"equations": [{"page": 1, "number": "(2)", "latex": "a = b"}]},
        {"tldr": "Short.", "equations": [{"equation": 1, "explanation": "E", "symbols": []}]},
    )
    [equation] = model.summarize(paper)["important_equations"]
    assert equation["latex"] == "a = b" and equation["place"] == {"page": 1, "number": "(2)"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    return TestClient(api.app)


def compare(client, monkeypatch, model, first=None, second=None, **links):
    monkeypatch.setattr(api, "get_summarizer", lambda: model)
    files = {"first_file": first, "second_file": second}
    return client.post("/compare-files", data=links, files={k: v for k, v in files.items() if v})


def test_two_pdfs_are_compared(client, monkeypatch):
    model = Model({"algorithms": [PLAIN]}, {"algorithms": [ROOT]})
    files = ("a.pdf", sample("averages.pdf")), ("b.pdf", sample("squares.pdf"))
    res = compare(client, monkeypatch, model, *files)
    assert res.status_code == 200
    body = res.json()
    assert [step["symbol"] for step in body["steps"]] == ["g", "m", "\\theta"]
    assert body["steps"][-1]["status"] == "changed"
    assert [(p["url"], p["by_model"]) for p in body["papers"]] == [(None, True)] * 2
    # The same files again: saved, so the model is not asked again.
    assert compare(client, monkeypatch, model, *files).json() == body
    assert len(model.asked) == 2


@pytest.mark.parametrize("answer, message", [
    (llm_summarizer.ModelUnavailable("x", rejected=True), "cannot read page images"),
    (llm_summarizer.ModelUnavailable("x"), "try again"),
])
def test_a_pdf_needs_its_equations_to_be_compared(client, monkeypatch, answer, message):
    res = compare(
        client, monkeypatch, Model(answer),
        ("a.pdf", sample("averages.pdf")), ("b.pdf", sample("squares.pdf")),
    )
    assert res.status_code == 503 and message in res.json()["detail"]


def test_refused_uploads(client, monkeypatch):
    pdf, tex = ("a.pdf", sample("averages.pdf")), ("b.tex", sample("squares.tex"))
    res = compare(client, monkeypatch, Model(), pdf, pdf)
    assert res.status_code == 422 and "different" in res.json()["detail"]
    assert compare(client, monkeypatch, Model(), ("a.docx", b"x"), tex).status_code == 415
    # No model that reads images, and no paper in the other box.
    res = compare(client, monkeypatch, SimpleNamespace(name="t5"), pdf, tex)
    assert res.status_code == 503 and "language model" in res.json()["detail"]
    assert compare(client, monkeypatch, Model(), tex).status_code == 422


@pytest.mark.parametrize("answer, status, reason", [
    ({"equations": [{"page": 1, "number": "(2)", "latex": "a = b"}]}, "read", "No equation for"),
    ("no JSON", "failed", "could not be read this time"),
])
def test_pdfs_without_an_algorithm_are_shown_side_by_side(client, monkeypatch, answer, status, reason):
    monkeypatch.setattr(config, "LLM_API_KEY", "x")
    summary = {"tldr": "Short.", "equations": [{"equation": 1, "explanation": "E", "symbols": []}]}
    # One uploaded PDF. Its pages are read once, for the comparison and for the summary.
    model = Model(answer, summary, summary)
    res = compare(
        client, monkeypatch, model, ("a.pdf", sample("averages.pdf")), ("b.tex", sample("squares.tex")),
    )
    found = res.json()
    assert res.status_code == 200 and found["kind"] == "overview" and reason in found["reason"]
    assert found["summaries"][0]["page_equations"] == status
    assert [p["file"] for p in found["papers"]] == ["a.pdf", "b.tex"]
    assert len(model.asked) == 3
