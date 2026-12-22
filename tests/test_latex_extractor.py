import pytest

from src.extractor.latex_extractor import LatexError, LatexExtractor, merge_project
from src.extractor.latex_macros import expand, read_macros

MAIN = r"""
\documentclass{article}
\newcommand{\R}{\mathbb{R}}
\newcommand{\norm}[2][2]{\|#2\|_{#1}}
\DeclareMathOperator{\Hom}{Hom}
\def\be{\begin{equation}}
\def\ee{\end{equation}}
\title{Spaces with {Nested} Braces\thanks{Funded}}
\author{Ada One}\author{Bob Two}
\begin{document}
\begin{abstract}We study $x$. % a hidden note
\end{abstract}
\section{Intro}
\input{parts/intro}
\section{Main \emph{result}}
\begin{align*} a &= b \label{eq:a} \end{align*}
\be \norm{x} \in \R \label{eq:b} \ee
See \eqref{eq:b} and \eqref{eq:b}. \input{missing}
\begin{thebibliography}{9} \[ not = real \] \end{thebibliography}
\end{document}
"""


@pytest.fixture
def paper():
    files = {"src/main.tex": MAIN, "src/parts/intro.tex": "From another file. \\[ c = \\Hom(A) \\]"}
    return LatexExtractor().extract(merge_project(files), "x")


def test_structure(paper):
    assert paper["title"] == "Spaces with Nested Braces"
    assert paper["authors"] == ["Ada One", "Bob Two"]
    assert "hidden" not in paper["abstract_latex"]
    assert [s["name"] for s in paper["sections"]] == ["Intro", "Main result"]
    assert "From another file" in paper["sections"][0]["latex"]


def test_equations_are_ranked_and_expanded(paper):
    first, second, third = paper["equations"]
    assert first == r"\|x\|_{2} \in \mathbb{R}"  # referenced twice
    assert second.startswith(r"\begin{aligned}a &= b")  # labelled
    assert third == r"c = \operatorname{Hom}(A)"


def test_include_loop_ends():
    files = {"a.tex": r"\documentclass{x}\begin{document}\input{b}", "b.tex": r"\input{b}B"}
    assert merge_project(files).endswith("B")


def test_no_main_file():
    with pytest.raises(LatexError):
        merge_project({"a.tex": "hello"})


def test_macro_name_that_starts_like_its_body():
    assert expand(r"\Om_1", read_macros(r"\newcommand{\Om}{\Omega}")) == r"\Omega_1"


def test_growing_macros_are_stopped():
    text = "".join(rf"\def\{a}{{\{b}\{b}\{b}\{b}\{b}\{b}\{b}\{b}}}" for a, b in ["ab", "bc", "cd", "de", "ef", "fg"])
    assert len(expand(r"\a", read_macros(text))) <= 20_000
