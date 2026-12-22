import json

import pytest

from src.models.errors import ModelUnavailable
from src.models.llm_summarizer import (
    LlmSummarizer, build_prompt, parse_answer, section_limit,
)

PAPER = {
    "title": "T", "authors": ["A"], "abstract": "Abs",
    "sections": [
        {"name": "Intro", "content": "", "latex": "short"},
        {"name": "Proof", "content": "", "latex": "y" * 5000},
    ],
    "equations": ["a = b", "c = d"],
}
ANSWER = {
    "tldr": "Done",
    "sections": [{"section": 1, "summary": "S1"}, {"section": 9, "summary": "bad"}],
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


def test_keeps_only_what_the_paper_has(llm):
    result = llm.summarize(PAPER)
    assert result["sections"] == [{"section_name": "Intro", "section_summary": "S1"}]
    assert [e["latex"] for e in result["important_equations"]] == ["c = d"]
    assert result["truncated"] is False


def test_retries_once(llm):
    llm.answers.insert(0, "not json")
    assert llm.summarize(PAPER)["tldr"] == "Done"
    llm.answers = ["{}", "{}"]
    with pytest.raises(ModelUnavailable):
        llm.summarize(PAPER)


def test_unescaped_latex_is_repaired():
    assert parse_answer('```json\n{"tldr": "$\\alpha$ \\\\gamma"}\n```').tldr == r"$\alpha$ \gamma"


def test_long_sections_are_cut_first():
    prompt, truncated = build_prompt(PAPER, ["a = b"], 2000)
    assert truncated
    assert "short" in prompt and len(prompt) < 2200
    assert section_limit([10, 100, 100], 110) == 50
    assert section_limit([10, 20], 100) == 20


def test_needs_settings():
    with pytest.raises(ModelUnavailable):
        LlmSummarizer()
