import shutil

import pytest

from src.equation_renderer.renderer import latex_to_png_base64

needs_tex = pytest.mark.skipif(
    not (shutil.which("pdflatex") and shutil.which("convert") and shutil.which("gs")),
    reason="needs pdflatex, ImageMagick and Ghostscript",
)


@needs_tex
def test_renders_equation():
    assert latex_to_png_base64("E = mc^2")


@needs_tex
def test_cannot_read_server_files(tmp_path):
    secret = tmp_path / "secret.tex"
    secret.write_text("SECRET")
    plain = latex_to_png_base64("x")
    leaked = latex_to_png_base64(rf"x \input{{{secret}}}")
    assert leaked in (None, plain)


def test_missing_tools_give_no_image(monkeypatch):
    monkeypatch.setattr("src.equation_renderer.renderer.TEX_ENV", {"PATH": ""})
    assert latex_to_png_base64("x") is None
