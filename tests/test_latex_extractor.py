import pytest

from src.extractor.latex_extractor import (
    LatexError,
    LatexExtractor,
    merge_project,
    readable,
    strip_comments,
    to_katex,
)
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


def test_text_after_the_references_is_kept_apart():
    source = MAIN.replace("\\end{document}", r"\section{Proofs} Last. \end{document}")
    paper = LatexExtractor().extract(source, "x")
    assert [s["name"] for s in paper["sections"]] == ["Intro", "Main result"]
    assert [(s["name"], s["latex"]) for s in paper["appendix"]] == [("Proofs", "Last.")]


def test_math_in_a_colour_box():
    source = r"so $x - (y \colorbox{green}{$+ \lambda x$})$ and $z$"
    assert readable(source) == r"so $x - (y {+ \lambda x})$ and $z$"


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


def test_files_that_multiply_are_stopped():
    files = {f"f{i}.tex": rf"\input{{f{i + 1}}}" * 10 for i in range(9)}
    files["main.tex"] = r"\documentclass{a}\begin{document}\input{f0}"
    with pytest.raises(LatexError, match="too large"):
        merge_project(files)


def test_large_macro_is_stopped():
    macros = read_macros(r"\newcommand{\a}{" + "x" * 1000 + "}")
    assert expand(r"\a" * 1000, macros) == r"\a" * 1000


def test_hidden_text_is_removed():
    text = strip_comments(
        r"A 5\% rise % note" "\n"
        r"\iffalse SECRET \fi \begin{comment}SECRET\end{comment}"
        r"\textcolor{white}{SECRET {x}} {\color{white} SECRET} \color[rgb]{1,1,1}"
        r"\textcolor[rgb]{1,1,1}{SECRET} \textcolor{red}{seen}"
    )
    assert "SECRET" not in text and "note" not in text
    assert r"A 5\% rise" in text and r"\textcolor{red}{seen}" in text


@pytest.mark.parametrize("macros, raw, expected", [
    (r"\newcommand{\Q}{Q}", r"h\sim\Q", r"h\sim Q"),
    (r"\newcommand{\ideal}[1]{\langle#1\rangle}", r"\ideal{A}", r"\langle A\rangle"),
    (r"\newcommand{\by}[1]{#1x}", r"\by{\alpha}", r"\alpha x"),
    ("", r"\left\{ x \right.", r"\left\{ x \right."),
    ("", "a = 0\\ ", "a = 0"),
    ("", r"\calN \to \bbZ_p", r"\mathcal{N} \to \mathbb{Z}_p"),
])
def test_equations_stay_valid(macros, raw, expected):
    assert to_katex(raw, "", read_macros(macros)) == expected


def test_wrapped_pdf_is_refused():
    """Adam (1412.6980) is like this; the real PDF is read instead."""
    files = {"a.tex": r"\documentclass{a}\begin{document}\includepdf[pages=-]{p.pdf}\end{document}"}
    with pytest.raises(LatexError, match="wraps a PDF"):
        merge_project(files)


def test_renamed_commands():  # Shampoo
    macros = read_macros(r"\let\oldnabla\nabla \renewcommand{\nabla}{\oldnabla\mkern-1mu}")
    assert expand(r"\nabla f + \oldnabla g", macros) == r"\nabla f + \nabla g"
    swap = read_macros(r"\let\temp\phi \let\phi\varphi \let\varphi\temp")
    assert expand(r"\phi", swap) == r"\phi"


def test_accent_on_a_styled_letter():
    assert readable(r"$\hat\mathbf{v} = \hat{v} + x$") == r"$\hat{\mathbf{v}} = \hat{v} + x$"


def test_commands_that_only_size_brackets():
    assert readable(r"$m = \qty(1-\beta) x$") == r"$m = (1-\beta) x$"


@pytest.mark.parametrize("heading, shown", [
    (r"The detector\label{sec:det}", "The detector"),
    (r"\texorpdfstring{$H\to ZZ$ channel}{H->ZZ channel}\label{s}", r"$H\to ZZ$ channel"),
    (r"\ensuremath{H{\to\,}\gamma}\ channel", r"$H{\to\,}\gamma$ channel"),
    (r"$\ensuremath{a}$ and b", "$a$ and b"),
    (r"Proof of Theorem \ref{thm:x}", "Proof of Theorem [ref]"),
])
def test_headings_look_as_printed(heading, shown):
    assert LatexExtractor._plain(heading) == shown


@pytest.mark.parametrize("latex, shown", [
    (r"\textbf{Speed.}\hskip 0.9em plus 0.3em minus 0.3em It is fast", "Speed. It is fast"),
    (r"\setlength{\tabcolsep}{-4pt}\begin{tabular}{l|p{3cm}} A & B \\[2pt] C \end{tabular}", "A & B C"),
    (r"\multicolumn{9}{c}{GPT-2} \multirow{2}{*}{Model} \rule{0pt}{2.0ex}x", "GPT-2 Model x"),
    (r"\specialrule{1pt}{-1pt}{0pt}\cmidrule(lr){2-3}\vskip -.5em y", "y"),
    (r"\parbox{0.85\linewidth}{Rows overlap} by $2$", "Rows overlap by $2$"),
    (r"\newcommand{\cZ}{\mathcal{Z}} Suppose we are given", "Suppose we are given"),
    (r"wide by 3 cm and 5 pt plus 2", "wide by 3 cm and 5 pt plus 2"),
    (r"\textbf{87.6} and \emph{0.9 em}", "87.6 and 0.9 em"),
    (r"\noindent \cite{key} introduced it", "[citation] introduced it"),
    (r"See \medskip\ref{tab:results} for details", "See [ref] for details"),
    (r"\noindent\textcolor{red}{New} result", "New result"),
    (r"\noindent\includegraphics[width=3cm]{figs/plot.pdf} Text", "Text"),
    (r"\noindent 5 in 10 runs failed", "5 in 10 runs failed"),
    (r"a\unskip\cite{key}", "a [citation]"),
    (r"\parskip 2pt\itemsep=-2pt\hskip 0.3\linewidth\vskip-\p@ z", "z"),
])
def test_layout_code_is_not_shown(latex, shown):
    assert readable(latex) == shown
