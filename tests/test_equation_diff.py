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
    (r"c / (d) e", r"c / (d e)"),
    (r"1 - c^t", r"1 - c^2"),
    (r"2 c", r"c"),
])
def test_not_equal(a, b):
    assert parse(a) != parse(b)


@pytest.mark.parametrize("latex", [
    r"\sum_i c", r"L(c)", r"c / d e", r"c +", r"(c", r"c = d", r"\nabla c", "(" * 40 + "c" + ")" * 40,
    r"(a+b)(c+d)(e+g)(h+k)(m+n)(p+q)(r+s)(u+v)",
])
def test_refused(latex):
    with pytest.raises(algebra.Unreadable):
        parse(latex)


def test_changes_are_marked_in_colour():
    a, b = algebra.marked(parse("a - b c / d"), parse("a - b e c / d - k"))
    assert a == r"a - \frac{b c}{d}"
    assert b == r"a - \frac{b c \textcolor{#2da44e}{e}}{d} \textcolor{#2da44e}{- k}"


# AdaBelief prints the algorithm of Adam next to its own, and colours the changes.
BESIDE = (
    r"$g_t \leftarrow \nabla f(\theta_{t-1})$ $m_t \leftarrow \beta_1 m_{t-1} + (1-\beta_1) g_t$ "
    r"$v_t \leftarrow \beta_2 v_{t-1} + (1-\beta_2) g_t^2$ "
    r"$\theta_t \leftarrow \theta_{t-1} - \frac{\alpha m_t}{\sqrt{v_t} + \epsilon}$ Adam Optimizer "
    r"$g_t \leftarrow \nabla f(\theta_{t-1})$ $m_t \leftarrow \beta_1 m_{t-1} + (1-\beta_1) g_t$ "
    r"$s_t \leftarrow \beta_2 s_{t-1}{+}(1{-}\beta_2){\color{blue}(g_t {-} m_t)^2 {+}\epsilon}$ "
    r"$\theta_t \leftarrow \prod_{\mathcal{F},\sqrt{s_t}} \Big(\theta_{t-1} - "
    r"\frac{\alpha m_t}{\sqrt{{\color{blue} s_t}} + \epsilon}\Big)$ AdaBelief Optimizer"
)


@pytest.mark.parametrize("title, own", [
    ("AdaBelief Optimizer: Adapting Stepsizes", ["g", "m", "s", "\\theta"]),
    ("Adam: A Method", ["g", "m", "v", "\\theta"]),
    ("Optimizer: Two Rules", None),  # both captions fit, so better none than a wrong one
    ("Another title", None),
])
def test_the_caption_shows_which_algorithm_is_the_papers_own(title, own):
    rule = update_rule({**paper(BESIDE), "title": title})
    assert (rule and [step["symbol"] for step in rule]) == own


def test_coloured_steps_and_projections_are_read():
    adam = {**paper(BESIDE), "title": "Adam: A Method"}
    belief = {**paper(BESIDE), "title": "AdaBelief Optimizer"}
    found = diff(adam, belief)
    last = found["steps"][-1]
    assert last["status"] == "changed"
    assert [(c["change"], c["latex"]) for c in last["changes"]] == [
        ("function added", "\\Pi"),
        ("factor removed", r"\frac{1}{\epsilon + \sqrt{v}}"),
        ("factor added", r"\frac{1}{\epsilon + \sqrt{s}}"),
    ]
    assert "prod" in last["second"]["original"]  # shown as the paper wrote it
    assert last["second"]["original"] in last["second"]["quote"] in BESIDE
    assert all(step["status"] == "same" for step in diff(belief, belief)["steps"][:3])


def test_a_quantity_that_only_one_paper_has():
    belief = paper(
        r"$g_t = \nabla f(\theta_{t-1})$ $m_t = \beta_1 m_{t-1} + (1-\beta_1) g_t$ "
        r"$s_t = \beta_2 s_{t-1} + (1-\beta_2) (g_t - m_t)^2$ $\hat{s}_t = s_t/(1-\beta_2^t)$ "
        r"$z_t = \max(z_{t-1}, s_t)$ $\theta_t = \theta_{t-1} - \alpha m_t / \sqrt{z_t}$"
    )
    rows = {r["second"]["symbol"]: r for r in diff(paper(ADAM), belief)["symbols"] if r["second"]}
    for symbol in ("s", "\\hat{s}", "z"):
        assert rows[symbol]["status"] in ("new", "not sure")
        assert rows[symbol]["second"]["quote"]
    rows = {r["first"]["symbol"]: r["status"] for r in diff(belief, belief)["symbols"] if r["first"]}
    assert rows["s"] == rows["\\hat{s}"] == rows["z"] == "same"


# What went wrong with papers that were not used to build this.
START = r"$g_t = \nabla f(\theta_{t-1})$ $m_t = \beta_1 m_{t-1} + (1-\beta_1) g_t$ "


def statuses(second):
    found = diff(paper(ADAM), paper(second))
    return {step["symbol"]: step["status"] for step in found["steps"]}, found


def test_a_computed_step_size_is_not_the_learning_rate():  # AdaBound
    _, found = statuses(
        START + r"$v_t = \beta_2 v_{t-1} + (1-\beta_2) g_t^2$ $\eta_t = \text{Clip}(\alpha/\sqrt{v_t})$ "
        r"$\theta_t = \theta_{t-1} - \eta_t m_t$"
    )
    row, = (r for r in found["symbols"] if r["second"] and r["second"]["symbol"] == "\\eta")
    assert row["status"] == "different" and "computes it" in row["reason"]
    assert "\\eta m" in found["steps"][-1]["changes"][-1]["latex"]


def test_a_rate_the_other_way_round_is_not_the_same():  # Adan
    steps, found = statuses(
        r"with decay rate $\beta_1$. $g_t = \nabla f(\theta_{t-1})$ $m_t = (1-\beta_1) m_{t-1} + \beta_1 g_t$ "
        r"$\theta_t = \theta_{t-1} - \alpha m_t$"
    )
    assert steps["m"] == "changed"
    row, = (r for r in found["symbols"] if r["second"] and r["second"]["symbol"] == "\\beta_1")
    assert row["status"] == "different"


def test_two_averages_of_one_symbol_are_not_compared():  # Adan
    steps, _ = statuses(
        START + r"$m_t = \beta_1 m_{t-1} + g_t$ $\theta_t = \theta_{t-1} - \alpha m_t$"
    )
    assert steps["m"] == "not sure"


def test_a_step_that_cannot_be_read_is_not_gone():  # AdaShift
    steps, _ = statuses(START + r"$v_t = \beta_2 v_{t-1} = 1$ $\theta_t = \theta_{t-1} - \alpha m_t$")
    assert steps["v"] == "not sure"
    steps, _ = statuses(START + r"$\theta_t[i] = \theta_{t-1}[i] - \alpha m_t[i]$")
    assert steps["\\theta"] == "changed" and steps["v"] == "removed"


def test_no_rule_without_an_update_of_the_parameters():  # AdaShift
    assert update_rule(paper(START + r"$p_t = p_{t-1} \beta_2$")) is None


def test_unknown_commands_are_not_functions():  # Adan
    steps, _ = statuses(START + r"$\theta_t = \theta_{t-1} - \alpha \foo(m_t)$")
    assert steps["\\theta"] == "not sure"
    steps, _ = statuses(START + r"$\theta_t = \theta_{t-1} - \alpha \text{sign}(m_t)$")
    assert steps["\\theta"] == "changed"


def test_symbols_of_the_own_rule_go_first():  # Adafactor
    steps, _ = statuses(
        r"Adam computes the gradient $g_t$ of the loss with parameters $x$. "
        r"$G_t = \nabla f(X_{t-1})$ $U_t = G_t / 2$ $X_t = X_{t-1} - \alpha U_t$ $\epsilon_1 = 10^{-30}$"
    )
    assert steps["g"] == "same" and steps["\\theta"] == "changed"
    assert "\\epsilon_1" not in steps


def test_the_starting_value_is_no_update():  # QHAdam
    assert update_rule(paper(START + r"$\theta_t = u_t + \theta_0$")) is None
    assert update_rule(paper(START + r"$\theta_1 = \theta_0 - \alpha m_t$")) is None


def test_renamed_formulas_stay_valid():  # Adafactor
    from src.equation_diff import _renamed

    assert _renamed(r"1_m^\top m", {"m": "n"}).split() == ["1_", "n^\\top", "n"]
    assert _renamed(r"\hat{\beta_2}_t x", {"x": "y"}).split() == [r"\hat{\beta}_{2,t}", "y"]


def changes(first, second):
    found = diff(paper(first), paper(second))
    return {s["symbol"]: [(c["change"], c["latex"]) for c in s["changes"]] for s in found["steps"]}, found


def test_a_fixed_symbol_that_can_now_change():  # AMSGrad
    text = START + r"$\theta_t = \theta_{t-1} - \alpha m_t$"
    indexed = text.replace(r"\beta_1", r"\beta_{1t}").replace(r"\alpha", r"\alpha_t")
    said, found = changes(text, indexed)
    assert said["m"] == [("index added", "\\beta_{1,t}")]
    assert said["\\theta"] == [("index added", "\\alpha_{t}")]
    assert found["check"]["status"] == "equal"  # for constant ones, and it says so
    assert found["check"]["constant"] == ["\\beta_{1,t}", "\\alpha_{t}"]
    said, _ = changes(indexed, text)
    assert said["m"] == [("index removed", "\\beta_1")]
    assert not any(changes(indexed, indexed)[0].values())


def test_an_older_value_is_another_value():  # AdaShift
    v = r"$v_t = \beta_2 v_{t-1} + (1-\beta_2) g_t^2$ "
    end = r"$\theta_t = \theta_{t-1} - \alpha m_t / \sqrt{v_t}$"
    said, found = changes(START + v + end, START + v.replace("g_t", "g_{t-n}") + end)
    assert any("{g}_{t-n}" in latex for _, latex in said["v"])
    assert found["check"]["status"] == "not computed"
    # Both count from the last value, only from another start.
    later = r"$g_t = \nabla f(\theta_t)$ $m_{t+1} = \beta_1 m_t + (1-\beta_1) g_t$ $\theta_{t+1} = \theta_t - \alpha m_{t+1}$"
    said, _ = changes(START + r"$\theta_t = \theta_{t-1} - \alpha m_t$", later)
    assert not any(said.values())


def test_the_difference_of_two_gradients_is_not_zero():  # Adan
    said, _ = changes(
        START + r"$\theta_t = \theta_{t-1} - \alpha m_t$",
        START + r"$\theta_t = \theta_{t-1} - \alpha (m_t + g_t - g_{t-1})$",
    )
    assert len(said["\\theta"]) == 2


def test_a_symbol_as_power():  # Padam
    text = START + r"$\theta_t = \theta_{t-1} - \alpha m_t / {(m_t + 1)}^{p}$"
    said, found = changes(START + r"$\theta_t = \theta_{t-1} - \alpha m_t$", text)
    assert any("^{p}" in latex for _, latex in said["\\theta"])
    assert "<" not in str(said) + str(found["check"])


def test_no_index_claim_about_an_unread_step():  # Adafactor
    v = r"$v_t = \beta_2 v_{t-1} + (1-\beta_2) g_t^2$ "
    end = r"$\theta_t = \theta_{t-1} - \alpha m_t / \sqrt{v_t}$"
    unread = r"$v_t = \beta_{2t} v_{t-1} + (1-\beta_{2t}) g_t^2 \foo$ "
    said, found = changes(START + v + end, START + unread + end)
    assert said["v"] == []
    assert "not sure" in {s["status"] for s in found["steps"]}


# Symbols that no text explains, matched by the equations that compute them.

def matched(first, second):
    found = diff(paper(first), paper(second))
    rows = {
        (r["first"] and r["first"]["symbol"], r["second"] and r["second"]["symbol"]): r
        for r in found["symbols"] if r["status"] == "same"
    }
    return {s["symbol"]: s["status"] for s in found["steps"]}, rows


def test_the_same_equation_proves_a_symbol():
    q = r"$q_t = \sqrt{m_t}$ $\theta_t = \theta_{t-1} - q_t$"
    said, rows = matched(START + q, START + q)
    assert set(said.values()) == {"same"}
    assert "same equation" in rows["q", "q"]["reason"]
    assert rows["q", "q"]["first"]["quote"] == rows["q", "q"]["second"]["quote"] == r"$q_t = \sqrt{m_t}$"
    said, rows = matched(START + q, START + q.replace("q_t", "z_t"))  # also with another letter
    assert set(said.values()) == {"same"} and ("q", "z") in rows


def test_another_equation_proves_nothing():
    q = r"$q_t = \sqrt{m_t}$ $\theta_t = \theta_{t-1} - q_t$"
    said, rows = matched(START + q, START + q.replace(r"\sqrt{m_t}", "m_t / 2"))
    assert ("q", "q") not in rows
    assert said["q"] == "removed" and said["{q'}"] == "added"


def test_an_equation_with_an_unknown_symbol_is_not_sure():
    q = r"$q_t = c m_t$ $\theta_t = \theta_{t-1} - q_t$"
    said, rows = matched(START + q, START + q)
    assert said["q"] == said["\\theta"] == "not sure" and ("q", "q") not in rows


def test_symbols_computed_from_each_other():  # Apollo
    q = r"$q_t = z_{t-1} + m_t$ $z_t = q_t / 2$ $\theta_t = \theta_{t-1} - z_t$"
    said, rows = matched(START + q, START + q)
    assert set(said.values()) == {"same"} and {("q", "q"), ("z", "z")} <= set(rows)
    said, _ = matched(START + q, START + q.replace("q_t / 2", "q_t / 3"))
    assert said["z"] == "removed" and said["{z'}"] == "added"


# Other ways to write an algorithm, from papers that were refused or misread.

STEP = r"$\theta_t = \theta_{t-1} - \alpha m_t$"


def rule_of(text, **extra):
    steps = update_rule({**paper(text), **extra})
    return [s["symbol"] for s in steps] if steps else None


def test_a_layer_index_is_no_power():  # NovoGrad
    text = START.replace("g_t", "g_t^l").replace("m_t", "m^l_t") + STEP.replace("m_t", "m^l_t")
    assert set(statuses(text + STEP)[0].values()) >= {"same"} and rule_of(text) == ["g", "m", "\\theta"]


def test_a_subgradient_is_a_gradient():  # Prodigy
    assert rule_of(START.replace(r"= \nabla f", r"\in \partial f") + STEP) == ["g", "m", "\\theta"]


def test_an_update_in_two_parts():  # NosAdam
    two = r"$\hat{\theta}_t = \theta_{t-1} - \alpha m_t$ $\theta_t = P(\hat{\theta}_t)$"
    assert rule_of(START + two) == ["g", "m", "\\hat{\\theta}", "\\theta"]


def test_an_algorithm_in_one_block():
    block = START.replace("$ $", r" \\ ").strip(" $").replace("=", "&=")
    text = r"$$\begin{aligned}" + block + r" \\ \theta_t &= \theta_{t-1} \\ &- \alpha m_t\end{aligned}$$"
    assert rule_of(text) == ["g", "m", "\\theta"]
    said, _ = matched(START + STEP, text)
    assert set(said.values()) == {"same"}


def test_the_update_is_of_what_the_gradient_is_taken_at():  # QHAdam's appendix
    other = r"$w_t = w_{t-1} + g_t$ $\theta_t = \theta_0 + w_t$"
    assert rule_of(START + other) is None


def test_a_step_before_the_gradient():  # Schedule-Free
    text = (START + STEP).replace(r"f(\theta_{t-1})", "f(y_t)")
    assert rule_of(r"$y_t = \theta_{t-1} + m_{t-1}$ " + text) == ["y", "g", "m", "\\theta"]
    # But not the last step of the algorithm above it.
    assert rule_of("Adam " + STEP + " Ours " + START + STEP) == ["g", "m", "\\theta"]


def test_equations_of_a_cited_method_are_not_the_papers_own():  # MARS
    assert rule_of("Shampoo [citation] introduces " + START + STEP) is None


def test_parameters_are_matched_by_their_update():  # D-Adaptation
    text = "exponential moving average parameters $\\beta_1$ " + START + STEP
    _, rows = matched(text, text.replace("\\theta", "x"))
    assert ("\\theta", "x") in rows and ("\\theta", "\\beta_1") not in rows


@pytest.mark.parametrize("latex, shown", [
    (r"x = \frac{1}{\sqrt[3]{v} + b}", r"\frac{1}{b + \sqrt[3]{v}}"),
    (r"x = b ||g||^2 + 1", r"1 + b {\|g\|}^{2}"),
    (r"x = \Pi_{\mathcal{F}}[g]", r"\Pi\left(g\right)"),
    (r"x = a \|g\| b \|v\|", r"a b \|g\| \|v\|"),
])
def test_roots_and_norms(latex, shown):
    text, symbols = canonical(latex)
    read = algebra.sum_latex(algebra.parse(text.split("=", 1)[1], symbols))
    assert sorted(read.split()) == sorted(shown.split())


def test_first_value_is_not_the_last():
    text = r"$g_t = \nabla f(x_t)$ $z_t = x_0 - \alpha g_t$ $x_{t+1} = (1-c) x_t + c z_t$"
    step = next(s for s in update_rule(paper(text)) if s["symbol"] == "z")
    assert "{x}_{0}" in step["symbols"] and "x" not in step["symbols"]
