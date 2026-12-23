import pytest

from src.equations import equation_roles

G = r"$g_t = \nabla f(\theta_{t-1})$ "


def roles(*texts):
    passages = [{"id": i, "display": t} for i, t in enumerate(texts, 1)]
    found = equation_roles({"passages": passages})
    for _, evidence in found.values():
        assert evidence["quote"] in passages[evidence["passage"] - 1]["display"]
    return {symbol: name for symbol, (name, _) in found.items()}


def test_adamw():
    assert roles(
        G + r"$\bm{m}_t \leftarrow \beta_1 \bm{m}_{t-1} + (1 - \beta_1) g_t$",
        r"$$v_{t,i} = \beta_{2} \cdot v_{t-1,i} + (1 - \beta_2) g^2_{t,i}$$"
        r" $\widehat{m_t} \gets m_t / (1 - \beta_1^t)$ $\hat{v}_t = \frac{v_t}{1-\beta_2^t}$"
        r" $\theta_t = \theta_{t-1} - \eta_t(\hat{m}_t/(\sqrt{\hat{v}_t} + \epsilon) + \lambda\theta_{t-1})$",
    ) == {
        "g": "gradient", "m": "first moment", "v": "second moment",
        "\\beta_1": "first moment decay rate", "\\beta_2": "second moment decay rate",
        "\\hat{m}": "corrected first moment", "\\hat{v}": "corrected second moment",
        "\\theta": "parameters", "\\eta": "learning rate", "\\lambda": "weight decay",
        "\\epsilon": "denominator constant",
    }


def test_amsgrad_maximum():
    found = roles(G, r"$v_t = b v_{t-1} + (1 - b) g_t^2$ $\hat{v}_t = \max(\hat{v}_{t-1}, v_t)$")
    assert found["\\hat{v}"] == "largest second moment"


@pytest.mark.parametrize("step", [r"\frac{\alpha m_t}{\sqrt{v_t}}", r"\frac{m_t}{2} \alpha"])
def test_update_with_a_fraction(step):
    found = roles(G + rf"$\theta_t = \theta_{{t-1}} - {step}$")
    assert found["\\theta"] == "parameters"
    assert found.get("\\alpha") in ("learning rate", None)


def test_pdf():
    text = "gt ← ∇θft(θt−1) mt ← β1 · mt−1 + (1 − β1) · gt vt ← β2 · vt−1 + (1 − β2) · g2t √vt + ˆϵ"
    assert roles(text) == {
        "g": "gradient", "m": "first moment", "v": "second moment",
        "\\beta_1": "first moment decay rate", "\\beta_2": "second moment decay rate",
    }  # the constant with a hat is not epsilon


@pytest.mark.parametrize("text", [
    r"$m_t = \beta m_{t-1} + (1 - \gamma) g_t$",  # two rates
    r"$m_t = \beta m_{t-1} + (1 - \beta) h_t$",  # h is unknown
    r"$m_t = \beta m_{t-1} + (1 - \beta) g_t^3$",
    r"$m_t = \beta m_{t-1} + (1 - \beta) (g_t + \lambda x_t)$",
    r"$\sum_{i=1}^n \nabla_i f$",
    r"$h^{} = 2$",
    r"$w = \nabla \times u$",
    r"$s = \|\nabla f\|$",
])
def test_other_forms_say_nothing(text):
    assert roles(G + text) == {"g": "gradient"}


def test_contradicting_equations_say_nothing():
    first, second = (rf"${x}_t = \beta {x}_{{t-1}} + (1 - \beta) g_t{p}$" for x, p in (("m", ""), ("v", "^2")))
    found = roles(G + first + " " + second)
    assert "\\beta" not in found and found["m"] == "first moment"


def test_average_of_the_distance_to_the_average():
    mean = r"$m_t = \beta m_{t-1} + (1 - \beta) g_t$ "
    for end in ("(g_t - m_t)^2$", r"{\color{blue}(g_t {-} m_t)^2 + \epsilon}$", r"(g_t - m_t)^2 + \epsilon$"):
        rule = r"$s_t = \gamma s_{t-1} + (1 - \gamma) " + end + r" $\hat{s}_t = s_t / (1 - \gamma^t)$"
        found = roles(G + mean + rule)
        assert found["s"] == "gradient variance"
        assert found["\\hat{s}"] == "corrected gradient variance"
        assert "s" not in roles(G + rule)  # what m is, is not known


def test_a_rate_that_weighs_the_new_value():
    found = roles(G + r"$m_t = (1 - \beta) m_{t-1} + \beta g_t$")
    assert found["\\beta"] == "weight of the new value" and found["m"] == "first moment"
    found = roles(G + r"$v_t = (1 + \beta) v_{t-1} + \beta g_t^2$")  # AdaX
    assert found["\\beta"] == "weight of the new value"


def test_second_derivatives_are_no_gradient():
    assert "h" not in roles(r"$h_t = u \odot \nabla (\langle \nabla f(x_t), u \rangle)$")
    assert "h" not in roles(r"$h_t = \nabla^2 f(x_t)$")
