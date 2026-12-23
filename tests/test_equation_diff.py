import pytest

from src import algebra
from src.equation_diff import diff, update_rule
from src.equations import canonical

START = r"learning rate $\alpha$ $g_t = \nabla f(\theta_{t-1})$ $m_t = \beta_1 m_{t-1} + (1-\beta_1) g_t$ "
SECOND = r"$v_t = \beta_2 v_{t-1} + (1-\beta_2) g_t^2$ "
ADAM = START + SECOND + (
    r"$\hat{m}_t = m_t/(1-\beta_1^t)$ $\hat{v}_t = v_t/(1-\beta_2^t)$"
    r" $\theta_t = \theta_{t-1} - \alpha \hat{m}_t / (\sqrt{\hat{v}_t} + \epsilon)$"
)
ADAMW = r"schedule multiplier $\eta_t$ " + ADAM.replace(
    r"\alpha \hat{m}_t / (\sqrt{\hat{v}_t} + \epsilon)",
    r"\eta_t (\alpha \hat{m}_t / (\sqrt{\hat{v}_t} + \epsilon) {+ \lambda \bm{\theta}_{t-1}})",
)


def paper(text):
    return {"passages": [{"id": 1, "display": text, "section_name": "Method", "page": None}]}


def compare(first, second):
    result = diff(paper(first), paper(second))
    steps = {}
    for step in result["steps"]:
        side = step["first"] or step["second"]
        symbol = side["latex"].split("=")[0].strip().split("_")[0]
        steps[symbol] = (step["status"], [(c["change"], c["latex"]) for c in step["changes"]])
    return steps, {n["symbol"]: n["shown"] for n in result["notation"]}


def test_adamw_adds_weight_decay():
    steps, _ = compare(ADAM, ADAMW)
    assert steps.pop("\\theta") == (
        "changed", [("factor added", "\\eta"), ("term added", "- \\eta \\lambda \\theta")]
    )
    assert {status for status, _ in steps.values()} == {"same"}


def test_a_paper_equals_itself_in_other_letters():
    other = ADAM.replace(r"\theta", "x").replace(r"\alpha", r"\eta")
    steps, notation = compare(ADAM, other)
    assert {status for status, _ in steps.values()} == {"same"}
    assert notation == {"x": "\\theta", "\\eta": "\\alpha"}


def test_swapped_letters_are_not_mixed_up():
    # As in Lion: β2 is the decay rate of m, and β1 is something else.
    lion = (
        r"$g_t = \nabla f(\theta_{t-1})$ $c_t = \beta_1 m_{t-1} + (1-\beta_1) g_t$"
        r" $\theta_t = \theta_{t-1} - \eta_t \text{sign}(c_t)$ $m_t = \beta_2 m_{t-1} + (1-\beta_2) g_t$"
    )
    steps, notation = compare(ADAM, lion)
    assert steps["m"][0] == "same" and steps["v"][0] == "removed" and steps["c"][0] == "added"
    assert notation["\\beta_2"] == "\\beta_1" and notation["\\beta_1"] == "{\\beta_1'}"
    assert ("term added", r"- \alpha \text{sign}\left(c\right)") in steps["\\theta"][1]


def test_corrected_in_place():
    lamb = ADAM.replace(r"\hat{m}_t", "m_t").replace(r"\hat{v}_t", "v_t")
    steps, notation = compare(ADAM, lamb)
    assert {status for status, _ in steps.values()} == {"same"}
    assert notation["corrected m"] == "\\hat{m}"


def test_same_hat_with_another_meaning():
    maximum = START + SECOND + (
        r"$\hat{v}_t = \max(\hat{v}_{t-1}, v_t)$ $\theta_t = \theta_{t-1} - \alpha m_t / \sqrt{\hat{v}_t}$"
    )
    lamb = ADAM.replace(r"\hat{m}_t", "m_t").replace(r"\hat{v}_t", "v_t")
    for first, second in ((ADAM, maximum), (maximum, lamb), (lamb, maximum)):
        steps, _ = compare(first, second)
        assert steps["\\hat{v}"][0] in ("added", "removed")


def test_unproven_symbols_give_not_sure():
    step = r"$\theta_t = \theta_{t-1} - \alpha m_t / \kappa$"
    steps, _ = compare(START + step, START + step)
    assert steps["\\theta"][0] == "not sure"  # nothing says what kappa is


def test_unreadable_step_gives_not_sure():
    step = r"$\theta_t = \theta_{t-1} - \alpha \sum_i m_{t,i}$"
    steps, _ = compare(START + step, START + step)
    assert steps["\\theta"][0] == "not sure"


def test_no_algorithm():
    assert diff(paper("Nothing."), paper(ADAM)) is None


def test_main_algorithm_goes_before_the_appendix():
    found = update_rule({**paper(ADAM), "appendix_passages": [{"id": 2, "display": ADAM + " $z = m_t$"}]})
    assert {step["passage"] for step in found} == {1}


def parse(latex):
    return algebra.parse(*canonical(latex))


@pytest.mark.parametrize("a, b", [
    (r"a - b(c d + e a)", r"a - e a b - b c d"),
    (r"\frac{c}{\sqrt{d} + e}", r"c / (e + \sqrt{d})"),
    (r"\sqrt{(1 - c^{t}) / d}", r"\sqrt{\frac{1 - c^t}{d}}"),
    (r"c (1 - d) {+ e}", r"e + c - c d"),
])
def test_equal(a, b):
    assert parse(a) == parse(b)


@pytest.mark.parametrize("a, b", [
    (r"c / (\sqrt{d} + e)", r"c / \sqrt{d + e}"),
    (r"c / d e", r"c / (d e)"),
    (r"1 - c^t", r"1 - c^2"),
    (r"2 c", r"c"),
])
def test_not_equal(a, b):
    assert parse(a) != parse(b)


@pytest.mark.parametrize("latex", [
    r"\sum_i c", r"L(c)", r"c +", r"(c", r"c = d", r"\nabla c", "(" * 40 + "c" + ")" * 40,
    r"(a+b)(c+d)(e+g)(h+k)(m+n)(p+q)(r+s)(u+v)",
])
def test_refused(latex):
    with pytest.raises(algebra.Unreadable):
        parse(latex)


def test_changes_are_marked_in_colour():
    a, b = algebra.marked(parse("a - b c / d"), parse("a - b e c / d - k"))
    assert a == r"a - \frac{b c}{d}"
    assert b == r"a - \frac{b c \textcolor{#2da44e}{e}}{d} \textcolor{#2da44e}{- k}"
