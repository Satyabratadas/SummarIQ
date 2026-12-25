import json

import pytest

from src.models import llm_summarizer
from src.models.errors import ModelUnavailable
from src.models.llm_summarizer import (
    LlmSummarizer, PaperSummary, build_prompt, parse_answer, section_limit,
)
from src.passages import number_passages

PAPER = {
    "title": "T", "authors": ["A"], "abstract": "The abstract of this paper.",
    "sections": [
        {"name": "Intro", "content": "", "latex": "We reach 28.4 BLEU here."},
        {"name": "Proof", "content": "", "latex": "\n\n".join(["word " * 200] * 9)},
    ],
    "equations": ["a = b", "c = d"],
}
ANSWER = {
    "tldr": [{"text": "It reaches 28.4 BLEU.", "sources": [2]}],
    "results": [
        {"text": "It reaches 99.9 BLEU.", "sources": ["P2"]},
        {"text": "Nobody said this.", "sources": [500]},
    ],
    "method": "A plain string",
    "sections": [
        {"section": 1, "summary": [{"text": "S1", "sources": 1}]},
        {"section": 9, "summary": []},
    ],
    "equations": [
        {"equation": 2, "explanation": "E", "symbols": [{"symbol": "$c$", "meaning": "m"}]},
        {"equation": 7, "explanation": "bad"},
    ],
}


@pytest.fixture
def llm(monkeypatch):
    llm = LlmSummarizer("http://x", "key", "model")
    llm.answers = [json.dumps(ANSWER)]
    monkeypatch.setattr(llm, "_chat", lambda messages: llm.answers.pop(0))
    return llm


def test_statements_point_to_passages(llm):
    result = llm.summarize(PAPER)
    assert result["tldr"] == [
        {"text": "It reaches 28.4 BLEU.", "sources": [2], "warning": None}
    ]
    assert result["passages"]["2"] == {
        "section": "Intro", "page": None, "text": "We reach 28.4 BLEU here.",
    }
    assert set(result["passages"]) == {"1", "2"}  # only the cited ones


def test_the_abstract_is_the_last_source():
    claim = PaperSummary(tldr=[{"text": "It works.", "sources": [1, 3, 2]}])
    result = LlmSummarizer._result(PAPER, number_passages(PAPER), [], claim, False)
    assert result["tldr"][0]["sources"] == [3, 2, 1]


def test_doubtful_statements_are_marked(llm):
    result = llm.summarize(PAPER)
    wrong_number, no_source = result["results"]
    assert "99.9" in wrong_number["warning"]
    assert no_source["sources"] == [] and "No source" in no_source["warning"]
    assert "No source" in result["method"][0]["warning"]


def test_keeps_only_what_the_paper_has(llm):
    result = llm.summarize(PAPER)
    assert [s["section_name"] for s in result["sections"]] == ["Intro"]
    assert [e["latex"] for e in result["important_equations"]] == ["c = d"]
    assert result["truncated"] is False


def test_retries_once(llm):
    llm.answers.insert(0, "not json")
    assert llm.summarize(PAPER)["tldr"]
    llm.answers = ["{}", "{}"]
    with pytest.raises(ModelUnavailable):
        llm.summarize(PAPER)


def test_unescaped_latex_is_repaired():
    answer = parse_answer('```json\n{"tldr": "$\\alpha$ \\\\gamma"}\n```')
    assert answer.tldr[0].text == r"$\alpha$ $\gamma$"  # the bare symbol gets dollar signs


def test_long_sections_are_cut_first():
    passages = number_passages(PAPER)
    prompt, sent, truncated = build_prompt(PAPER, passages, ["a = b"], 4000)
    assert truncated and len(prompt) < 4200
    assert "28.4 BLEU" in prompt and "[...]" in prompt
    assert len(sent) < len(passages)
    assert section_limit([10, 100, 100], 110) == 50
    assert section_limit([10, 20], 100) == 20


def test_needs_settings():
    with pytest.raises(ModelUnavailable):
        LlmSummarizer()


@pytest.mark.parametrize("latex", [
    r"$d \times k$", r"$\text{a}$", r"$\beta$", r"$\frac{1}{2}$", r"$\rho$", r"$\nu_t$",
    r"$\nabla f$", r"$a \neq b$", r"$\underline{u}$", r"$\notag$", r"$\nonumber$",
    r"$\natural$", r"$\newline$", r"$\nleqq$", r"$a \nless b$", r"$\nexists x$", r"$\not\in$",
    r"\nu", r"\natural", r"costs 5\$ and $a \ni b$",
    r"$$a \nless b$$", r"$$\nexists x$$", r"\[a \nless b\]", r"\(a \nless b\)", r"$$a \ni b$$",
    r"\begin{equation}a \nless b\end{equation}", r"\begin{align*}a \nsim b\end{align*}",
    r"$$\norm{b}$$ and $c \nless d$", r"$a$$b \nless c$",
])
def test_latex_that_looks_like_a_json_escape(latex):
    for written in (latex, latex.replace("\\", "\\\\")):  # not escaped, escaped
        assert parse_answer(f'{{"tldr": "{written}"}}').tldr[0].text == latex


@pytest.mark.parametrize("text", [
    r"$a$ is smaller\nless than $b$", r"costs 5\\$\nless than before", r"one\nTwo",
    r"$$\nx = 1\n$$", r"$$\ni = 1$$", r"\\[\nx = 1\n\\]", r"$$a \\\\\nb$$",
    r"\\begin{align}\nx = 1\n\\end{align}", r"$$a$$ is smaller\nless than b",
    r"\\[a\\] is smaller\nless than b", r"$$a \\\\$$ is smaller\nless than b",
])
def test_line_breaks_are_kept(text):
    assert "\n" in parse_answer(f'{{"tldr": "{text}"}}').tldr[0].text


def test_escaped_display_math_is_kept():
    latex = "$$\\begin{aligned}\na &= b \\\\[2pt]\nx &\\nless y \\\\\n\\end{aligned}$$\nless is more"
    assert parse_answer(json.dumps({"tldr": latex})).tldr[0].text == latex


def test_real_escapes_are_kept():
    assert parse_answer(r'{"tldr": "a\nnew \"line\" \u00e9"}').tldr[0].text == 'a\nnew "line" é'


class Reply:
    text = ""

    def __init__(self, status):
        self.status_code, self.ok = status, status == 200

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(ANSWER)}}]}


@pytest.mark.parametrize("statuses, message", [
    ([503, 503, 200], None), ([503] * 3, "busy"), ([429], "quota"), ([400], "an error"),
])
def test_only_a_busy_model_is_asked_again(monkeypatch, statuses, message):
    left, waits = list(statuses), []
    monkeypatch.setattr(llm_summarizer.requests, "post", lambda *a, **k: Reply(left.pop(0)))
    monkeypatch.setattr(llm_summarizer.time, "sleep", waits.append)
    model = LlmSummarizer("http://x", "key", "model")
    if message:
        with pytest.raises(ModelUnavailable, match=message):
            model.summarize(PAPER)
    else:
        assert model.summarize(PAPER)["tldr"]
    assert not left and len(waits) == len(statuses) - 1


@pytest.mark.parametrize("written, shown", [
    (r"the L\infty-norm", r"the $L_\infty$-norm"),
    (r"the \ell_\infty error of \theta_t.", r"the $\ell_\infty$ error of $\theta_t$."),
    (r"$L_\infty$, $$\alpha$$ and \(\beta\) stay", r"$L_\infty$, $$\alpha$$ and \(\beta\) stay"),
    (r"a path C:\users and \unknown stay", r"a path C:\users and \unknown stay"),
])
def test_symbols_without_dollar_signs_get_them(written, shown):
    note = {"equation": 1, "explanation": "E", "symbols": [{"symbol": "$x$", "meaning": written}]}
    answer = parse_answer(json.dumps({"tldr": written, "equations": [note]}))
    assert answer.tldr[0].text == shown and answer.equations[0].symbols[0].meaning == shown
