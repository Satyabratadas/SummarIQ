from src.extractor.latex_extractor import LatexExtractor
from src.passages import number_passages
from src.symbols import symbol_table

LATEX = r"""\documentclass{article}\newcommand{\vc}[1]{\textbf{#1}}\begin{document}
\section{Method}
\textbf{given} base learning rate $\alpha \in \R$, momentum factor $\beta_1 = 0.9$,
\textbf{initialize} first moment vector $\vc{m}_{t=0} \leftarrow \vc{0}$.
$\hat{\vc{m}}_t \leftarrow \vc{m}_t / (1 - \beta_1^t)$,
$\theta_t \leftarrow \theta_{t-1} - \alpha \hat{\vc{m}}_t / (\sqrt{\hat{v}_t} + \epsilon)$.

Here $\lambda$ defines the rate of the weight decay per step, and $\lambda'$ is unused.
$\theta_T$: final parameters $k \gets 0$. The value is $x$. We use $\eta_t$: w * $\lambda$.
\end{document}"""

# The way a PDF comes out: no $, and subscripts in line.
PDF = """Require: α: Step length Require: β1, β2 ∈ [0, 1): Decay rates for the averages
Require: f (θ): Noisy objective function with parameters θ m0 ← 0 (Initialize 1st moment vector)
while θt not converged do gt ← ∇θft(θt−1) (Get gradients w.r.t. objective at timestep t)
mt ← mt/(1 − βt1) (Compute corrected moment estimate) θt ← θt−1 − α · mt/(√vt + ϵ)
It holds when the coefficient β1,t decay exponentially with λ, that is close to 1.""".replace("\n", " ")


def table(paper):
    paper["passages"] = number_passages(paper)
    text = {p["id"]: p["display"] for p in paper["passages"]}
    rows = {}
    for row in symbol_table(paper):
        for d in row["definitions"]:
            assert d["quote"] in text[d["passage"]]  # always copied from the paper
        rows[row["symbol"]] = [d["meaning"] for d in row["definitions"]]
    return rows


def latex_table():
    return table(LatexExtractor().extract(LATEX, "x"))


def pdf_table():
    return table({"sections": [{"name": "Method", "pages": [(2, PDF)]}]})


def test_latex_definitions():
    rows = latex_table()
    assert rows["\\alpha"] == ["base learning rate"]
    assert rows["\\beta_1"] == ["momentum factor"]
    assert rows["m"] == ["first moment vector"]
    assert rows["\\lambda"] == ["defines the rate of the weight decay per step"]


def test_undefined_symbols_are_not_guessed():
    rows = latex_table()
    assert rows["\\epsilon"] == [] and rows["\\hat{m}"] == [] and rows["\\hat{v}"] == []
    assert rows["k"] == []  # the words before it describe theta
    assert rows["x"] == [] and rows["\\eta"] == []  # code is not a meaning


def test_pdf_definitions():
    rows = pdf_table()
    assert rows["\\alpha"] == ["Step length"]
    assert rows["\\beta_1"][0] == rows["\\beta_2"][0] == "Decay rates for the averages"
    assert rows["m"] == ["1st moment vector"]  # not the corrected one, whose hat is lost
    assert rows["\\epsilon"] == []
    assert not {"w", "r", "e"} & set(rows)


def test_same_symbol_can_mean_different_things():
    assert "weight decay" in latex_table()["\\lambda"][0]
    assert pdf_table()["\\lambda"] == ["β1,t decay exponentially with λ"]
