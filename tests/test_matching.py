import pytest

from src.matching import match_symbols, quantity
from src.symbols import writes


def paper(*texts):
    return {"passages": [{"id": i, "display": t} for i, t in enumerate(texts, 1)]}


ADAM = paper(
    "Require: α: Stepsize Require: β1, β2 ∈ [0, 1): Exponential decay rates for the moment"
    " estimates Require: f (θ): Stochastic objective function with parameters θ"
    " m0 ← 0 (Initialize 1st moment vector) gt ← ∇θft(θt−1) (Get gradients)"
    " mt ← β1 · mt−1 + (1 − β1) · gt (Update) θt ← θt−1 − α · mt/(√vt + ϵ)",
    "It holds when the coefficient β1,t decay exponentially with λ, that is close to 1.",
)
ADAMW = paper(
    r"\textbf{given} learning rate $\alpha \in \R$, momentum factor $\beta_1 = 0.9$, $\beta_2$,"
    r" first moment vector $m_0 \leftarrow 0$, schedule multiplier $\eta_t \in \R$,"
    r" parameter vector $\theta_0 \in \R^n$."
    r" $\theta_t \leftarrow \theta_{t-1} - \eta_t (\alpha m_t / \epsilon + \lambda \theta_{t-1})$",
    r"Here $\lambda$ defines the rate of the weight decay per step.",
    r"Large weights $x$ are regularized less.",
)


def match(first, second):
    rows = match_symbols(first, second)
    for row in rows:
        for side, source in ((row["first"], first), (row["second"], second)):
            if side and side["quote"]:
                assert side["quote"] in source["passages"][side["passage"] - 1]["display"]
        # Never an answer without the sentence behind it.
        if row["status"] != "not sure":
            sides = [side for side in (row["first"], row["second"]) if side]
            assert all(side["quote"] for side in sides)
            assert len(sides) == (1 if row["status"] in ("new", "gone") else 2)
    return {
        tuple(side and side["symbol"] for side in (row["first"], row["second"])): row["status"]
        for row in rows
    }


def test_adam_and_adamw():
    rows = match(ADAM, ADAMW)
    assert rows["\\lambda", "\\lambda"] == "different"
    assert rows[None, "\\eta"] == "new"
    for symbol in ("\\alpha", "\\beta_1", "m", "\\theta"):
        assert rows[symbol, symbol] == "same"
    # Defined in one paper or in none.
    assert rows["\\beta_2", "\\beta_2"] == rows["\\epsilon", "\\epsilon"] == "not sure"
    assert rows[None, "x"] == "not sure"  # a side remark; theta is the match


def test_other_direction():
    rows = match(ADAMW, ADAM)
    assert rows["\\lambda", "\\lambda"] == "different"
    assert rows["\\eta", None] == "gone"


LION = paper(
    "AdamW Optimizer given $\\beta_1$ $g_t \\leftarrow \\nabla f(\\theta_{t-1})$"
    " $m_t \\leftarrow \\beta_1 m_{t-1} + (1 - \\beta_1)g_t$ return $\\theta_t$"
    " Lion Optimizer (ours) given $\\beta_1$, $\\beta_2$ $g_t \\leftarrow \\nabla f(\\theta_{t-1})$"
    " $c_t \\leftarrow \\beta_1 m_{t-1} + (1-\\beta_1)g_t$"
    " $m_t \\leftarrow \\beta_2 m_{t-1} + (1 - \\beta_2)g_t$",
)


def test_equations_find_swapped_names():
    rows = match(ADAM, LION)
    assert rows["\\beta_1", "\\beta_2"] == "same"  # both are the decay rate of m
    assert rows["\\beta_1", "\\beta_1"] == "different"
    assert rows["m", "m"] == rows["g", "g"] == "same"


def test_renamed_symbols():
    first = paper("We use learning rate $\\eta$ here.")
    second = paper("The step size $\\alpha$ is small. The schedule multiplier $\\eta$ is not.")
    rows = match(first, second)
    assert rows["\\eta", "\\alpha"] == "same"
    assert rows["\\eta", "\\eta"] == "different"  # easy to misread


def test_two_candidates_are_not_guessed():
    first = paper("We use learning rate $a_1$ here.")
    second = paper("The step size $b_1$ is small. The step size $b_2$ is large.")
    assert set(match(first, second).values()) == {"not sure"}


@pytest.mark.parametrize("text", [
    "Then $w_{\\eta}$ is used.",  # the letter
    "It has a schedule multiplier too.",  # the meaning
])
def test_new_needs_no_trace_in_the_other_paper(text):
    second = paper("The schedule multiplier $\\eta$ is fixed.")
    assert match(paper("Nothing here."), second) == {(None, "\\eta"): "new"}
    assert match(paper(text), second) == {(None, "\\eta"): "not sure"}


def test_writes():
    latex = paper("$$\\hat{\\bm{m}}_t$$ and u $\\varepsilon$")
    assert writes(latex, "\\hat{m}") and writes(latex, "t") and writes(latex, "\\epsilon")
    assert not writes(latex, "u") and not writes(latex, "\\eta") and not writes(latex, "h")
    assert writes(ADAM, "t") and writes(ADAM, "\\lambda") and not writes(ADAM, "\\eta")


@pytest.mark.parametrize("meaning, name", [
    ("gradient of the stochastic objective f", "gradient"),
    ("moving average of the gradient", "first moment"),
    ("weight decay/L$_2$ regularization factor", "weight decay"),
    ("L$_2$ coefficient", "weight decay"),
    ("loss of the model with parameters $x$", "objective"),
    ("first moment parameter", "first moment decay rate"),  # AdaX
    ("second moment parameter", "second moment decay rate"),
    ("effective stepsize", None),
    ("squared gradient", None),
    ("variance of the adaptive learning rate", None),
    ("parameters and the gradients", None),
    ("optimizer", None),
])
def test_quantity(meaning, name):
    assert quantity(meaning) == name
