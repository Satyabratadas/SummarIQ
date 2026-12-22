from deployment.gradio_app import render


def test_paper_text_is_escaped():
    html, images = render({
        "title": "<script>alert(1)</script>",
        "sections": [{"section_name": "<b>x", "section_summary": "a < b"}],
        "important_equations": [
            {"equation_number": 1, "latex": "<img src=x>", "raw_image_base64": None}
        ],
    })
    assert "<script>" not in html
    assert "<img" not in html
    assert "a &lt; b" in html
    assert images == []
