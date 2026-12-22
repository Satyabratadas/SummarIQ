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
