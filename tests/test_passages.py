import pytest

from src.extractor.latex_extractor import LatexExtractor, readable
from src.extractor.pdf_extractor import PdfExtractor
from src.passages import MAX_CHARS, check_claim, number_passages, join_formulas


def test_pdf_passages_know_their_page():
    paper = PdfExtractor().extract_sections_from_file("tests/samples/averages.pdf", "x")
    passages = number_passages(paper)
    assert [p["id"] for p in passages] == list(range(1, len(passages) + 1))
    assert passages[0]["section_name"] == "Abstract"
    pages = [p["page"] for p in passages[1:]]
    assert pages == sorted(pages) and pages[0] == 1 and pages[-1] > 4


def test_latex_passages_expand_macros():
    source = (
        r"\newcommand{\R}{\mathbb{R}}\begin{document}\section{One}"
        "\nFirst point about $\\R$.\n\n" + "Long sentence here. " * 200
    )
    passages = number_passages(LatexExtractor().extract(source, "x"))
    assert passages[0]["display"].startswith(r"First point about $\mathbb{R}$.")
    assert len(passages) > 3
    assert all(len(p["text"]) <= MAX_CHARS for p in passages)


def test_readable():
    text = readable(
        r"\begin{theorem}\label{t} Let $x<1$ \emph{be} 5\% \cite{a,b} by \eqref{e}."
        r"\subsection{Next}"
        r"\[ y = 2 \]\end{theorem}"
    )
    assert text == "Theorem: Let $x<1$ be 5% [citation] by [ref]. Next. $$y = 2$$"


@pytest.mark.parametrize("claim, source, warns", [
    ("It scores 28.4.", "a score of 28.4 points", False),
    ("It scores 28.5.", "a score of 28.4 points", True),
    ("It uses 1,000 papers.", "we use 1000 papers", False),
    ("It uses 1000 papers.", "we use 1{,}000 papers", False),
    ("It has 3 parts.", "it has three parts", False),
])
def test_numbers_are_checked(claim, source, warns):
    assert bool(check_claim(claim, [{"text": source}])) is warns


@pytest.mark.parametrize("text, joined", [
    ("Compute $g$ = $f(x)$.", "Compute $g = f(x)$."),
    ("$u$ = $a/$max$(1, b)$", r"$u = a/ \max (1, b)$"),
    ("$a$ and $b$ $c$", "$a$ and $b$ $c$"),
    ("$$a$$ = $b$", "$$a$$ = $b$"),
    (r"costs \$5 = $x$", r"costs \$5 = $x$"),
    ("no formula", "no formula"),
])
def test_formulas_typed_in_parts(text, joined):  # CAME
    assert join_formulas(text) == joined


def test_number_inside_a_macro_is_found():
    cited = [{"text": r"it reaches \significance", "display": r"it reaches $6.0\,\sigma$"}]
    assert check_claim("It reaches 6.0 standard deviations.", cited) is None
    assert "6.1" in check_claim("It reaches 6.1 standard deviations.", cited)
