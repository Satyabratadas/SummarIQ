import math

import pytest

from src.equation_diff import _rewrite, diff, update_rule
from src.number_check import _Rule
from tests.test_equation_diff import ADAM, ADAMW, SECOND, START, paper


def result(first, second):
    found = diff(paper(first), paper(second))["check"]
    return found["status"], found["settings"]


def test_adamw_becomes_adam():
    settings = {"\\lambda": 0, "\\eta": 1}
    assert result(ADAM, ADAMW) == result(ADAMW, ADAM) == ("equal when", settings)


def test_the_same_rule_written_differently():
    other = ADAM.replace(
        r"\alpha \hat{m}_t / (\sqrt{\hat{v}_t} + \epsilon)",
        r"\frac{\hat{m}_t \alpha}{\epsilon + \sqrt{\hat{v}_t}}",
    )
    assert result(ADAM, other) == ("equal", {})


@pytest.mark.parametrize("old, new", [
    (r"+ \epsilon)", r"- \epsilon)"),
    (r"(1-\beta_1) g_t", r"(1+\beta_1) g_t"),
    (r"v_t/(1-\beta_2^t)", r"v_t/(1-\beta_1^t)"),
    (r"\sqrt{\hat{v}_t}", r"\hat{v}_t"),
])
def test_small_mistakes_are_noticed(old, new):
    changed = ADAM.replace(old, new)
    assert changed != ADAM and result(ADAM, changed)[0] != "equal"


@pytest.mark.parametrize("step", [
    r"$\theta_t = \theta_{t-1} - \alpha \phi(m_t)$",  # what is phi?
    r"$\theta_t = \theta_{t-1} - \alpha \sum_i m_{t,i}$",  # not readable
    r"$\theta_t = \theta_{t-1} - \alpha m_t$ $\theta_t = \theta_{t-1} - m_t$",  # which one?
    r"$\theta_t = \theta_{t-1} - \alpha m_t^q$",  # a power or an index?
    r"$\theta_t = \theta_0 - \alpha m_t + 0 \theta_{t-1}$",  # needs the first value
    r"$\theta_t = \theta_{t-1} - \alpha u_t$ $u_t = m_t / 2$",  # u is computed too late
])
def test_open_questions_are_not_computed(step):
    assert result(START + step, START + step)[0] == "not computed"


@pytest.mark.parametrize("text, decay", [(ADAM, False), (ADAMW, True)])
def test_against_code_written_by_hand(text, decay):
    alpha, beta1, beta2, epsilon, eta, decay_rate = 0.1, 0.9, 0.99, 1e-3, 0.5, 0.2
    start, noise = [1.0, -2.0, 0.5], [[0.3, -0.1, 0.2], [0.1, 0.4, -0.6], [-0.7, 0.2, 0.1]]

    expected = []
    theta, m, v = list(start), [0.0] * 3, [0.0] * 3
    for t, shift in enumerate(noise, 1):
        for i in range(3):
            g = theta[i] + shift[i]
            m[i] = beta1 * m[i] + (1 - beta1) * g
            v[i] = beta2 * v[i] + (1 - beta2) * g * g
            step = alpha * (m[i] / (1 - beta1 ** t)) / (math.sqrt(v[i] / (1 - beta2 ** t)) + epsilon)
            theta[i] -= eta * (step + decay_rate * theta[i]) if decay else step
        expected += theta

    rule = _Rule([_rewrite(step, {}) for step in update_rule(paper(text))])
    settings = {"\\alpha": alpha, "\\beta_1": beta1, "\\beta_2": beta2, "\\epsilon": epsilon}
    if decay:
        settings |= {"\\eta": eta, "\\lambda": decay_rate}
    assert rule.settings == set(settings)
    assert rule.run(start, settings, noise) == pytest.approx(expected, rel=1e-12)


def test_steps_after_the_update_use_the_old_average():
    late = START.replace("$m_t = ", "$c_t = ") + (
        r"$\theta_t = \theta_{t-1} - \alpha \text{sign}(c_t)$ $m_t = \beta_2 m_{t-1} + (1-\beta_2) g_t$"
    )
    assert result(late, late) == ("equal", {})
    assert result(late, START + SECOND + r"$\theta_t = \theta_{t-1} - \alpha m_t$")[0] == "different"


STEP = r"\theta_t = \theta_{t-1} - \alpha \hat{m}_t / (\sqrt{\hat{v}_t} + \epsilon)"


def test_what_is_assumed_is_said():
    step = START + r"$\theta_t = \theta_{t-1} - \alpha m_t / \kappa$"
    found = diff(paper(step), paper(step))["check"]
    assert found["status"] == "equal" and found["assumed"] == ["\\kappa"]
    found = diff(paper(ADAM), paper(ADAM))["check"]
    assert found["status"] == "equal" and not found["assumed"] and not found["projection"]


def test_projection():
    projected = ADAM.replace(STEP, STEP.replace("= ", r"= \Pi_{F}(") + ")")
    found = diff(paper(ADAM), paper(projected))["check"]
    assert found["status"] == "equal" and found["projection"]


def test_padam_becomes_amsgrad():
    """Derived by hand: v^p is √v for p = 1/2."""
    root = START + SECOND + r"$\theta_t = \theta_{t-1} - \alpha m_t / \sqrt{v_t}$"
    power = root.replace(r"\sqrt{v_t}", "v_t^p")
    assert result(root, power) == result(power, root) == ("equal when", {"p": "1/2"})


def test_adamod_becomes_adam():
    """Derived by hand: with β3 = 0, s is the step size itself, and so is the minimum."""
    adamod = ADAM.replace(f"${STEP}$", (
        r"$\eta_t = \alpha / (\sqrt{\hat{v}_t} + \epsilon)$ $s_t = \beta_3 s_{t-1} + (1-\beta_3) \eta_t$ "
        r"$\hat{\eta}_t = \min(\eta_t, s_t)$ $\theta_t = \theta_{t-1} - \hat{\eta}_t \hat{m}_t$"
    ))
    assert adamod != ADAM and result(ADAM, adamod) == ("equal when", {"\\beta_3": 0})


def test_other_names_for_the_same_thing():
    """κ in one paper can be 1 − ρ of the other: then the rules are not called different."""
    one = START + r"$\theta_t = \theta_{t-1} - \alpha \kappa m_t$"
    assert result(one, one.replace(r"\kappa", r"\zeta")) == ("equal when", {"\\zeta": "\\kappa"})
    assert result(one, one.replace(r"\kappa", r"(1-\zeta)")) == ("equal when", {"\\zeta": "1 - \\kappa"})


def test_no_agreement_by_standing_still():
    one = START + r"$\theta_t = \theta_{t-1} - \kappa m_t$"
    other = START + r"$\theta_t = \theta_{t-1} - \zeta m_t^2$"
    assert result(one, other) == ("different", {})
