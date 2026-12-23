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
    r"$\theta_t = \theta_{t-1} - \alpha m_t / \kappa$",  # is it the same kappa?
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
