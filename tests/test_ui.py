from deployment.gradio_app import render


def test_paper_text_is_escaped():
    page = render({
        "title": "<script>alert(1)</script>",
        "tldr": "[click](javascript:x) and $a < b$",
        "sections": [{"section_name": "<b>x", "section_summary": "ok"}],
        "important_equations": [{"latex": "x <img src=y>\n\n+ 1"}],
    })
    assert "<script" not in page and "<b>" not in page and "<img" not in page
    assert "[click](" not in page
    assert r"$a \lt  b$" in page
    assert "+ 1\n$$" in page


def test_pdf_without_equations_says_so():
    assert "not PDFs" in render({"title": "T", "source_type": "pdf"})


def test_statement_opens_to_its_source():
    page = render({
        "title": "T",
        "tldr": [
            {"text": "Result <b>", "sources": [4], "warning": None},
            {"text": "Doubtful", "sources": [], "warning": "No source given."},
        ],
        "passages": {"4": {"section": "Intro", "page": 2, "text": "Says <i>\n\nso"}},
    })
    first, second = [x for x in page.split("\n") if x.startswith("<details>")]
    assert "<summary>Result &lt;b&gt;</summary>" in first
    assert "From the paper: <b>Intro, page 2</b>" in first and "Says &lt;i&gt; so" in first
    assert "⚠️" in second and "No source given." in second


def test_missing_limitations_are_mentioned():
    page = render({"title": "T", "limitations": [], "passages": {
        "1": {"section": "Intro", "page": None, "text": "x"}}})
    assert "### Limitations" in page and "None were found" in page
    assert "Limitations" not in render({"title": "T"})  # T5 never looks for them
